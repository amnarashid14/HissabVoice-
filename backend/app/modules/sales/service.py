"""Transactional sale recording and business-scoped sale history."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    InsufficientStockError,
    NotFoundError,
    ValidationAppError,
)
from app.modules.business.models import Business
from app.modules.inventory.models import StockMovement
from app.modules.inventory.repository import InventoryRepository
from app.modules.inventory.schemas import StockAdjustmentResponse
from app.modules.inventory.service import InventoryService, compute_request_hash
from app.modules.products.models import ProductCostVersion
from app.modules.sales.models import Sale, SaleCorrection, SaleCostAllocation
from app.modules.sales.repository import SaleRepository
from app.modules.sales.schemas import SaleCreateRequest, SaleResponse
from app.shared.enums import MovementType, StockReasonCode

_CENT = Decimal("0.01")


class SaleService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = SaleRepository(session)
        self.idempotency_repo = InventoryRepository(session)

    async def record_sale(
        self,
        *,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: SaleCreateRequest,
        idempotency_key: str,
        voice_command_id: uuid.UUID | None = None,
    ) -> SaleResponse:
        now = datetime.now(UTC)
        request_hash = compute_request_hash(
            {
                "endpoint": "sales.create",
                "product_id": str(payload.product_id),
                "quantity": str(payload.quantity),
                "unit_code": payload.unit_code.value,
                "voice_command_id": str(voice_command_id) if voice_command_id else None,
            }
        )

        existing = await self.idempotency_repo.get_idempotency_for_update(
            business_id=business_id,
            idempotency_key=idempotency_key,
        )
        if existing is not None:
            if existing.expires_at > now:
                if existing.request_hash != request_hash:
                    raise ConflictError(
                        message="Idempotency-Key was already used with a different payload.",
                        code="IDEMPOTENCY_PAYLOAD_MISMATCH",
                    )
                if existing.status == "completed" and existing.response_payload is not None:
                    return SaleResponse.model_validate(existing.response_payload)
                raise ConflictError(
                    message="A request with this Idempotency-Key is already in progress.",
                    code="IDEMPOTENCY_IN_PROGRESS",
                )
            await self.idempotency_repo.delete_idempotency_record(existing.id)
            await self.session.flush()

        settings = get_settings()
        try:
            idem = await self.idempotency_repo.create_idempotency_record(
                business_id=business_id,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                status="processing",
                expires_at=now + timedelta(hours=settings.idempotency_ttl_hours),
            )
            product = await self.repo.get_product_for_update(
                business_id=business_id,
                product_id=payload.product_id,
            )
            if product is None:
                raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
            if not product.is_active:
                raise ValidationAppError(
                    message="Archived products cannot receive sales.",
                    code="PRODUCT_INACTIVE",
                )
            if payload.unit_code.value != product.unit_code:
                raise ValidationAppError(
                    message=f"Unit mismatch: expected '{product.unit_code}'.",
                    code="UNIT_MISMATCH",
                    details={
                        "expected_unit": product.unit_code,
                        "provided_unit": payload.unit_code.value,
                    },
                )
            if product.selling_price is None:
                raise ConflictError(
                    message="Set a selling price for this product before recording a sale.",
                    code="SALE_PRICE_NOT_SET",
                )

            previous_stock = Decimal(product.current_stock)
            quantity = Decimal(payload.quantity)
            if previous_stock < quantity:
                raise InsufficientStockError(
                    available_stock=str(previous_stock),
                    requested_quantity=str(quantity),
                )

            cost_versions = await self.repo.get_cost_versions_for_update(
                business_id=business_id,
                product_id=product.id,
            )
            available_cost_stock = sum(
                (Decimal(version.quantity_remaining) for version in cost_versions),
                Decimal("0"),
            )
            if available_cost_stock < quantity:
                raise ConflictError(
                    message="Cost history does not match the product stock balance.",
                    code="COST_LEDGER_OUT_OF_SYNC",
                    details={
                        "product_stock": str(previous_stock),
                        "cost_ledger_stock": str(available_cost_stock),
                    },
                )

            business = await self.session.get(Business, business_id)
            currency = (business.default_currency if business else None) or "PKR"
            unit_price = Decimal(product.selling_price)
            total = (unit_price * quantity).quantize(_CENT, rounding=ROUND_HALF_UP)
            sale = Sale(
                business_id=business_id,
                product_id=product.id,
                user_id=user_id,
                voice_command_id=voice_command_id,
                product_name_ur=product.name_ur,
                product_name_en=product.name_en,
                unit_code=product.unit_code,
                quantity=quantity,
                unit_price=unit_price,
                total_amount=total,
                currency=currency,
            )
            await self.repo.create_sale(sale)

            remaining_to_allocate = quantity
            for version in cost_versions:
                if remaining_to_allocate <= Decimal("0"):
                    break
                version_remaining = Decimal(version.quantity_remaining)
                allocation_quantity = min(version_remaining, remaining_to_allocate)
                unit_cost = Decimal(version.unit_cost) if version.unit_cost is not None else None
                allocation_total = (
                    (unit_cost * allocation_quantity).quantize(_CENT, rounding=ROUND_HALF_UP)
                    if unit_cost is not None
                    else None
                )
                self.session.add(
                    SaleCostAllocation(
                        business_id=business_id,
                        sale_id=sale.id,
                        product_cost_version_id=version.id,
                        quantity=allocation_quantity,
                        unit_cost=unit_cost,
                        total_cost=allocation_total,
                    )
                )
                version.quantity_remaining = version_remaining - allocation_quantity
                remaining_to_allocate -= allocation_quantity

            product.current_stock = previous_stock - quantity
            if product.current_stock == Decimal("0"):
                product.is_active = False
                product.archived_at = now
            movement = StockMovement(
                business_id=business_id,
                product_id=product.id,
                user_id=user_id,
                voice_command_id=voice_command_id,
                sale_id=sale.id,
                movement_type=MovementType.STOCK_OUT.value,
                quantity_change=-quantity,
                previous_stock=previous_stock,
                new_stock=product.current_stock,
                reason="sale",
                reason_code="sale",
            )
            self.session.add(movement)
            result = SaleResponse(
                id=sale.id,
                business_id=business_id,
                product_id=product.id,
                product_name_ur=sale.product_name_ur,
                product_name_en=sale.product_name_en,
                unit_code=sale.unit_code,
                quantity=sale.quantity,
                unit_price=sale.unit_price,
                total_amount=sale.total_amount,
                currency=sale.currency,
                created_at=sale.created_at,
                stock_after=product.current_stock,
            )
            idem.status = "completed"
            idem.response_payload = result.model_dump(mode="json")
            await self.session.commit()
            return result
        except IntegrityError as exc:
            await self.session.rollback()
            reread = await self.idempotency_repo.get_idempotency_for_update(
                business_id=business_id,
                idempotency_key=idempotency_key,
            )
            if reread is not None and reread.request_hash != request_hash:
                raise ConflictError(
                    message="Idempotency-Key was already used with a different payload.",
                    code="IDEMPOTENCY_PAYLOAD_MISMATCH",
                ) from exc
            if (
                reread is not None
                and reread.status == "completed"
                and reread.response_payload is not None
            ):
                return SaleResponse.model_validate(reread.response_payload)
            raise ConflictError(
                message="Duplicate concurrent sale request.",
                code="IDEMPOTENCY_CONFLICT",
            ) from exc
        except Exception:
            await self.session.rollback()
            raise

    async def list_sales(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID | None,
        start_at: datetime | None,
        end_at: datetime | None,
        page: int,
        page_size: int,
    ) -> tuple[list[SaleResponse], int]:
        rows, total = await self.repo.list_sales(
            business_id=business_id,
            product_id=product_id,
            start_at=start_at,
            end_at=end_at,
            page=page,
            page_size=page_size,
        )
        return [SaleResponse.model_validate(row) for row in rows], total

    async def correct_entry_mistake_sales_and_stock(
        self,
        *,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        product_id: uuid.UUID,
        quantity: Decimal,
        unit_code: str,
        reason_note: str | None = None,
        voice_command_id: uuid.UUID | None = None,
        commit: bool = True,
        sale_ids: list[uuid.UUID] | None = None,
    ) -> StockAdjustmentResponse:
        """Reduce mistaken sale quantities and stock together, preserving correction history.

        ``sale_ids`` are the sales the owner identified on review (in order). Without them
        the most recent sales are used, which the preview only allows when unambiguous.
        """
        if quantity <= Decimal("0"):
            raise ValidationAppError(
                message="Correction quantity must be greater than zero.",
                code="INVALID_QUANTITY",
            )
        product = await self.repo.get_product_for_update(
            business_id=business_id,
            product_id=product_id,
        )
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
        if not product.is_active:
            raise ValidationAppError(
                message="Archived products cannot receive stock corrections.",
                code="PRODUCT_INACTIVE",
            )
        if product.unit_code != unit_code:
            raise ValidationAppError(
                message=f"Unit mismatch: expected '{product.unit_code}'.",
                code="UNIT_MISMATCH",
            )
        if Decimal(product.current_stock) < quantity:
            raise InsufficientStockError(
                available_stock=str(product.current_stock),
                requested_quantity=str(quantity),
            )

        sales = await self.repo.get_recent_sales_for_correction(
            business_id=business_id,
            product_id=product_id,
        )
        if sale_ids:
            by_id = {sale.id: sale for sale in sales}
            missing = [str(sale_id) for sale_id in sale_ids if sale_id not in by_id]
            if missing:
                raise ConflictError(
                    message="The selected sale changed or no longer matches this product.",
                    code="SALE_REVIEW_STALE",
                    details={"sale_ids": missing},
                )
            sales = [by_id[sale_id] for sale_id in sale_ids]
        available_sales = sum((Decimal(sale.quantity) for sale in sales), Decimal("0"))
        if available_sales < quantity:
            raise ConflictError(
                message="The correction is larger than the recorded sale quantity.",
                code="SALE_CORRECTION_EXCEEDS_HISTORY",
                details={"recorded_sales": str(available_sales), "requested": str(quantity)},
            )

        remaining = quantity
        correction_plan: list[
            tuple[Sale, Decimal, list[tuple[SaleCostAllocation, ProductCostVersion]]]
        ] = []
        for sale in sales:
            if remaining <= Decimal("0"):
                break
            sale_quantity = Decimal(sale.quantity)
            correction_quantity = min(sale_quantity, remaining)
            allocations = await self.repo.get_sale_allocations_for_update(
                business_id=business_id,
                sale_id=sale.id,
            )
            allocated_quantity = sum(
                (Decimal(allocation.quantity) for allocation, _ in allocations),
                Decimal("0"),
            )
            if allocated_quantity < correction_quantity:
                raise ConflictError(
                    message=(
                        "Sale cost allocations are incomplete; this correction "
                        "cannot be valued safely."
                    ),
                    code="SALE_COST_ALLOCATION_INCOMPLETE",
                )
            correction_plan.append((sale, correction_quantity, allocations))
            remaining -= correction_quantity

        for sale, correction_quantity, allocations in correction_plan:
            previous_quantity = Decimal(sale.quantity)
            corrected_quantity = previous_quantity - correction_quantity
            sale.quantity = corrected_quantity
            sale.total_amount = (
                Decimal(sale.unit_price) * corrected_quantity
            ).quantize(_CENT, rounding=ROUND_HALF_UP)
            self.session.add(
                SaleCorrection(
                    business_id=business_id,
                    sale_id=sale.id,
                    user_id=user_id,
                    voice_command_id=voice_command_id,
                    previous_quantity=previous_quantity,
                    corrected_quantity=corrected_quantity,
                    reason_code=StockReasonCode.ENTRY_MISTAKE.value,
                    reason_note=reason_note,
                )
            )

            restore_remaining = correction_quantity
            for allocation, cost_version in allocations:
                if restore_remaining <= Decimal("0"):
                    break
                allocation_quantity = Decimal(allocation.quantity)
                restored = min(allocation_quantity, restore_remaining)
                cost_version.quantity_remaining = (
                    Decimal(cost_version.quantity_remaining) + restored
                )
                new_allocation_quantity = allocation_quantity - restored
                if new_allocation_quantity == Decimal("0"):
                    await self.session.delete(allocation)
                else:
                    allocation.quantity = new_allocation_quantity
                    allocation.total_cost = (
                        (Decimal(allocation.unit_cost) * new_allocation_quantity).quantize(
                            _CENT,
                            rounding=ROUND_HALF_UP,
                        )
                        if allocation.unit_cost is not None
                        else None
                    )
                restore_remaining -= restored

        adjustment = await InventoryService(self.session).remove_stock(
            business_id=business_id,
            user_id=user_id,
            product_id=product_id,
            quantity=quantity,
            unit_code=unit_code,
            reason_code=StockReasonCode.ENTRY_MISTAKE,
            reason_note=reason_note,
            voice_command_id=voice_command_id,
            commit=False,
        )
        if commit:
            await self.session.commit()
        return adjustment

    async def correct_sale(
        self,
        *,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        sale_id: uuid.UUID,
        corrected_quantity: Decimal,
        expected_previous_quantity: Decimal | None = None,
        reason_note: str | None = None,
        voice_command_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> dict[str, object]:
        """Void (corrected_quantity=0) or reduce a recorded sale and put the goods back.

        The sale keeps its sale-time price; the FIFO cost layers it used are restored, a
        stock-in movement linked to the sale is written, and an append-only correction row
        preserves the original quantity.
        """
        if corrected_quantity < Decimal("0"):
            raise ValidationAppError(
                message="Corrected quantity cannot be negative.", code="INVALID_QUANTITY"
            )
        sale = await self.repo.get_sale_for_update(business_id=business_id, sale_id=sale_id)
        if sale is None:
            raise NotFoundError(message="Sale not found.", code="SALE_NOT_FOUND")
        previous_quantity = Decimal(sale.quantity)
        if expected_previous_quantity is not None and previous_quantity != Decimal(
            expected_previous_quantity
        ):
            raise ConflictError(
                message="This sale changed after preview. Review the correction again.",
                code="SALE_REVIEW_STALE",
            )
        if corrected_quantity >= previous_quantity:
            raise ValidationAppError(
                message="A correction must reduce the sale quantity.",
                code="INVALID_SALE_CORRECTION",
            )
        restored_quantity = previous_quantity - corrected_quantity
        product = await self.repo.get_product_for_update(
            business_id=business_id, product_id=sale.product_id
        )
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")

        allocations = await self.repo.get_sale_allocations_for_update(
            business_id=business_id, sale_id=sale.id
        )
        restore_remaining = restored_quantity
        for allocation, cost_version in allocations:
            if restore_remaining <= Decimal("0"):
                break
            allocation_quantity = Decimal(allocation.quantity)
            restored = min(allocation_quantity, restore_remaining)
            cost_version.quantity_remaining = Decimal(cost_version.quantity_remaining) + restored
            remaining_allocation = allocation_quantity - restored
            if remaining_allocation == Decimal("0"):
                await self.session.delete(allocation)
            else:
                allocation.quantity = remaining_allocation
                allocation.total_cost = (
                    (Decimal(allocation.unit_cost) * remaining_allocation).quantize(
                        _CENT, rounding=ROUND_HALF_UP
                    )
                    if allocation.unit_cost is not None
                    else None
                )
            restore_remaining -= restored
        if restore_remaining > Decimal("0"):
            raise ConflictError(
                message="Sale cost allocations are incomplete; this sale cannot be restored.",
                code="SALE_COST_ALLOCATION_INCOMPLETE",
            )

        previous_total = Decimal(sale.total_amount)
        sale.quantity = corrected_quantity
        sale.total_amount = (Decimal(sale.unit_price) * corrected_quantity).quantize(
            _CENT, rounding=ROUND_HALF_UP
        )
        action = "sale_void" if corrected_quantity == Decimal("0") else "sale_correction"
        self.session.add(
            SaleCorrection(
                business_id=business_id,
                sale_id=sale.id,
                user_id=user_id,
                voice_command_id=voice_command_id,
                previous_quantity=previous_quantity,
                corrected_quantity=corrected_quantity,
                reason_code=action,
                reason_note=reason_note,
            )
        )

        previous_stock = Decimal(product.current_stock)
        new_stock = previous_stock + restored_quantity
        product.current_stock = new_stock
        if not product.is_active and product.archived_at is not None:
            product.is_active = True
            product.archived_at = None
        movement = StockMovement(
            business_id=business_id,
            product_id=product.id,
            user_id=user_id,
            voice_command_id=voice_command_id,
            movement_type=MovementType.STOCK_IN.value,
            quantity_change=restored_quantity,
            previous_stock=previous_stock,
            new_stock=new_stock,
            reason=reason_note or action,
            reason_code=StockReasonCode.ENTRY_MISTAKE.value,
            reason_note=reason_note or action,
            sale_id=sale.id,
        )
        self.session.add(movement)
        await self.session.flush()
        if commit:
            await self.session.commit()
        return {
            "action": action,
            "sale_id": str(sale.id),
            "product_id": str(product.id),
            "product_name_ur": sale.product_name_ur,
            "product_name_en": sale.product_name_en,
            "previous_quantity": str(previous_quantity),
            "corrected_quantity": str(corrected_quantity),
            "previous_total": str(previous_total),
            "corrected_total": str(sale.total_amount),
            "stock_before": str(previous_stock),
            "stock_after": str(new_stock),
            "unit_code": product.unit_code,
        }

    async def list_correction_candidates(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
        min_quantity: Decimal,
        limit: int = 5,
    ) -> list[Sale]:
        """Recent sales of a product large enough to absorb a correction of min_quantity."""
        sales = await self.repo.list_recent_sales(
            business_id=business_id, product_id=product_id, limit=50
        )
        return [sale for sale in sales if Decimal(sale.quantity) >= min_quantity][:limit]
