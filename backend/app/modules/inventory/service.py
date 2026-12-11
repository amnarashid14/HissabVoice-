"""Transaction-safe InventoryService with Decimal precision, locking, and idempotency."""

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    InsufficientStockError,
    NotFoundError,
    ValidationAppError,
)
from app.modules.inventory.models import IdempotencyRecord
from app.modules.inventory.repository import InventoryRepository
from app.modules.inventory.schemas import (
    InventorySummaryResponse,
    LowStockItemResponse,
    StockAdjustmentRequest,
    StockAdjustmentResponse,
    StockMovementResponse,
    UnitStockBucket,
)
from app.modules.products.models import Product, ProductCostVersion
from app.modules.products.repository import ProductRepository
from app.shared.enums import MovementType, StockOperation, StockReasonCode
from app.shared.schemas import PaginatedResponse


def compute_request_hash(payload: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 hash of a JSON-compatible request payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class InventoryService:
    """Handles all stock reads and transactional stock modifications."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = InventoryRepository(session)
        self.product_repo = ProductRepository(session)

    async def _add_cost_version(
        self,
        *,
        product: Product,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        quantity: Decimal,
        unit_cost: Decimal | None,
    ) -> None:
        if quantity <= Decimal("0"):
            return
        resolved_cost = unit_cost if unit_cost is not None else product.purchase_price
        result = await self.session.execute(
            select(ProductCostVersion)
            .where(
                ProductCostVersion.business_id == business_id,
                ProductCostVersion.product_id == product.id,
            )
            .order_by(ProductCostVersion.version_number.desc())
            .limit(1)
            .with_for_update()
        )
        latest = result.scalar_one_or_none()
        if latest is not None and latest.unit_cost == resolved_cost:
            latest.quantity_received = Decimal(latest.quantity_received) + quantity
            latest.quantity_remaining = Decimal(latest.quantity_remaining) + quantity
        else:
            self.session.add(
                ProductCostVersion(
                    business_id=business_id,
                    product_id=product.id,
                    version_number=(latest.version_number + 1) if latest else 1,
                    unit_cost=resolved_cost,
                    quantity_received=quantity,
                    quantity_remaining=quantity,
                    received_by=user_id,
                )
            )
        if resolved_cost is not None:
            product.purchase_price = resolved_cost

    async def _consume_cost_versions(
        self,
        *,
        product: Product,
        business_id: uuid.UUID,
        quantity: Decimal,
    ) -> None:
        if quantity <= Decimal("0"):
            return
        result = await self.session.execute(
            select(ProductCostVersion)
            .where(
                ProductCostVersion.business_id == business_id,
                ProductCostVersion.product_id == product.id,
                ProductCostVersion.quantity_remaining > Decimal("0"),
            )
            .order_by(ProductCostVersion.version_number.asc())
            .with_for_update()
        )
        versions = list(result.scalars().all())
        available = sum(
            (Decimal(version.quantity_remaining) for version in versions),
            Decimal("0"),
        )
        if available < quantity:
            raise ConflictError(
                message="Product stock does not match its cost-version balances.",
                code="COST_LEDGER_OUT_OF_SYNC",
                details={
                    "product_stock": str(product.current_stock),
                    "cost_ledger_stock": str(available),
                },
            )
        remaining = quantity
        for version in versions:
            if remaining <= Decimal("0"):
                break
            taken = min(Decimal(version.quantity_remaining), remaining)
            version.quantity_remaining = Decimal(version.quantity_remaining) - taken
            remaining -= taken

    async def _lock_active_product_and_check_unit(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
        unit_code: str,
        allow_restock_recovery: bool = False,
    ) -> Product:
        product = await self.product_repo.get_by_id_for_update(
            business_id=business_id,
            product_id=product_id,
        )
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
        if not product.is_active:
            recoverable = (
                allow_restock_recovery
                and product.archived_at is not None
                and datetime.now(UTC) - product.archived_at <= timedelta(days=30)
            )
            if not recoverable:
                raise BadRequestError(
                    message="This archived product is outside its 30-day restock window.",
                    code="PRODUCT_INACTIVE",
                )
        if unit_code != product.unit_code:
            raise ValidationAppError(
                message=(
                    f"Unit mismatch for '{product.name}': expected '{product.unit_code}', "
                    f"got '{unit_code}'."
                ),
                code="UNIT_MISMATCH",
                details={
                    "expected_unit": product.unit_code,
                    "provided_unit": unit_code,
                },
            )
        return product

    async def add_stock(
        self,
        *,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        product_id: uuid.UUID,
        quantity: Decimal,
        unit_code: str,
        unit_cost: Decimal | None = None,
        reason_code: StockReasonCode | None = StockReasonCode.RESTOCK,
        reason_note: str | None = None,
        reason: str | None = None,
        voice_command_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> StockAdjustmentResponse:
        if quantity <= Decimal("0"):
            raise ValidationAppError(
                message="Quantity must be strictly positive when adding stock.",
                code="INVALID_QUANTITY",
            )
        if unit_cost is None:
            raise ValidationAppError(
                message="Unit cost is required when receiving stock.",
                code="UNIT_COST_REQUIRED",
            )
        reason_code = reason_code or StockReasonCode.RESTOCK

        product = await self._lock_active_product_and_check_unit(
            business_id=business_id,
            product_id=product_id,
            unit_code=unit_code,
            allow_restock_recovery=True,
        )
        previous_stock = Decimal(product.current_stock)
        new_stock = previous_stock + quantity
        await self._add_cost_version(
            product=product,
            business_id=business_id,
            user_id=user_id,
            quantity=quantity,
            unit_cost=unit_cost,
        )
        product.current_stock = new_stock
        product.is_active = True
        product.archived_at = None

        movement = await self.repo.create_movement(
            business_id=business_id,
            product_id=product.id,
            user_id=user_id,
            voice_command_id=voice_command_id,
            movement_type=MovementType.STOCK_IN.value,
            quantity_change=quantity,
            previous_stock=previous_stock,
            new_stock=new_stock,
            reason=reason_note or reason or reason_code.value,
            reason_code=reason_code.value,
            reason_note=reason_note,
        )
        if commit:
            await self.session.commit()

        return StockAdjustmentResponse(
            product_id=product.id,
            product_name=product.name,
            previous_stock=previous_stock,
            quantity_change=quantity,
            new_stock=new_stock,
            unit_code=product.unit_code,
            movement_type=MovementType.STOCK_IN,
            movement_id=movement.id,
        )

    async def remove_stock(
        self,
        *,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        product_id: uuid.UUID,
        quantity: Decimal,
        unit_code: str,
        reason_code: StockReasonCode | None = None,
        reason_note: str | None = None,
        reason: str | None = None,
        voice_command_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> StockAdjustmentResponse:
        if quantity <= Decimal("0"):
            raise ValidationAppError(
                message="Quantity must be strictly positive when removing stock.",
                code="INVALID_QUANTITY",
            )
        if reason_code is None:
            raise ValidationAppError(
                message="A reason must be selected when removing stock.",
                code="STOCK_REASON_REQUIRED",
            )
        if reason_code in (
            StockReasonCode.RESTOCK,
            StockReasonCode.SALE,
            StockReasonCode.OPENING_BALANCE,
        ):
            raise ValidationAppError(
                message="Choose a non-sale reason for removing stock.",
                code="STOCK_REASON_INVALID",
            )
        if reason_code == StockReasonCode.OTHER and not (reason_note or reason):
            raise ValidationAppError(
                message="A note is required when the selected reason is other.",
                code="STOCK_REASON_NOTE_REQUIRED",
            )

        product = await self._lock_active_product_and_check_unit(
            business_id=business_id,
            product_id=product_id,
            unit_code=unit_code,
        )
        previous_stock = Decimal(product.current_stock)
        if previous_stock < quantity:
            raise InsufficientStockError(
                available_stock=str(previous_stock),
                requested_quantity=str(quantity),
            )

        new_stock = previous_stock - quantity
        quantity_change = -quantity
        await self._consume_cost_versions(
            product=product,
            business_id=business_id,
            quantity=quantity,
        )
        product.current_stock = new_stock
        if new_stock == Decimal("0"):
            product.is_active = False
            product.archived_at = datetime.now(UTC)

        movement = await self.repo.create_movement(
            business_id=business_id,
            product_id=product.id,
            user_id=user_id,
            voice_command_id=voice_command_id,
            movement_type=MovementType.STOCK_OUT.value,
            quantity_change=quantity_change,
            previous_stock=previous_stock,
            new_stock=new_stock,
            reason=reason_note or reason or reason_code.value,
            reason_code=reason_code.value,
            reason_note=reason_note or reason,
        )
        if commit:
            await self.session.commit()

        return StockAdjustmentResponse(
            product_id=product.id,
            product_name=product.name,
            previous_stock=previous_stock,
            quantity_change=quantity_change,
            new_stock=new_stock,
            unit_code=product.unit_code,
            movement_type=MovementType.STOCK_OUT,
            movement_id=movement.id,
        )

    async def set_stock(
        self,
        *,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        product_id: uuid.UUID,
        target_stock: Decimal,
        unit_code: str,
        unit_cost: Decimal | None = None,
        reason_code: StockReasonCode | None = None,
        reason_note: str | None = None,
        reason: str | None = None,
        voice_command_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> StockAdjustmentResponse:
        if target_stock < Decimal("0"):
            raise ValidationAppError(
                message="Target stock cannot be negative.",
                code="NEGATIVE_STOCK_PROHIBITED",
            )
        if reason_code is None:
            raise ValidationAppError(
                message="A reason must be selected when correcting stock.",
                code="STOCK_REASON_REQUIRED",
            )
        if reason_code in (
            StockReasonCode.RESTOCK,
            StockReasonCode.SALE,
            StockReasonCode.OPENING_BALANCE,
        ):
            raise ValidationAppError(
                message="Choose a non-sale reason for correcting stock.",
                code="STOCK_REASON_INVALID",
            )
        if reason_code == StockReasonCode.OTHER and not (reason_note or reason):
            raise ValidationAppError(
                message="A note is required when the selected reason is other.",
                code="STOCK_REASON_NOTE_REQUIRED",
            )

        product = await self._lock_active_product_and_check_unit(
            business_id=business_id,
            product_id=product_id,
            unit_code=unit_code,
            allow_restock_recovery=True,
        )
        previous_stock = Decimal(product.current_stock)

        # No-op balance check: do not mutate product or write unnecessary audit movement
        if target_stock == previous_stock:
            if commit:
                await self.session.commit()
            return StockAdjustmentResponse(
                product_id=product.id,
                product_name=product.name,
                previous_stock=previous_stock,
                quantity_change=Decimal("0"),
                new_stock=previous_stock,
                unit_code=product.unit_code,
                movement_type=MovementType.STOCK_SET,
                movement_id=None,
                no_op=True,
            )

        quantity_change = target_stock - previous_stock
        if quantity_change > Decimal("0"):
            if unit_cost is None:
                raise ValidationAppError(
                    message="Unit cost is required when increasing stock.",
                    code="UNIT_COST_REQUIRED",
                )
            await self._add_cost_version(
                product=product,
                business_id=business_id,
                user_id=user_id,
                quantity=quantity_change,
                unit_cost=unit_cost,
            )
        else:
            await self._consume_cost_versions(
                product=product,
                business_id=business_id,
                quantity=-quantity_change,
            )
        product.current_stock = target_stock
        if target_stock == Decimal("0"):
            product.is_active = False
            product.archived_at = datetime.now(UTC)

        movement = await self.repo.create_movement(
            business_id=business_id,
            product_id=product.id,
            user_id=user_id,
            voice_command_id=voice_command_id,
            movement_type=MovementType.STOCK_SET.value,
            quantity_change=quantity_change,
            previous_stock=previous_stock,
            new_stock=target_stock,
            reason=reason_note or reason or reason_code.value,
            reason_code=reason_code.value,
            reason_note=reason_note or reason,
        )
        if commit:
            await self.session.commit()

        return StockAdjustmentResponse(
            product_id=product.id,
            product_name=product.name,
            previous_stock=previous_stock,
            quantity_change=quantity_change,
            new_stock=target_stock,
            unit_code=product.unit_code,
            movement_type=MovementType.STOCK_SET,
            movement_id=movement.id,
        )

    async def execute_adjustment_with_idempotency(
        self,
        *,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: StockAdjustmentRequest,
        idempotency_key: str,
    ) -> StockAdjustmentResponse:
        settings = get_settings()
        request_hash = compute_request_hash(
            {
                "endpoint": "inventory.adjustments",
                "product_id": str(payload.product_id),
                "operation": payload.operation.value,
                "quantity": str(payload.quantity),
                "unit_code": payload.unit_code.value,
                "reason": payload.reason,
                "reason_code": payload.reason_code.value if payload.reason_code else None,
                "reason_note": payload.reason_note,
                "unit_cost": str(payload.unit_cost) if payload.unit_cost is not None else None,
            }
        )

        now = datetime.now(UTC)
        existing = await self.repo.get_idempotency_for_update(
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
                    return StockAdjustmentResponse.model_validate(existing.response_payload)
                raise ConflictError(
                    message="A request with this Idempotency-Key is already in progress.",
                    code="IDEMPOTENCY_IN_PROGRESS",
                )
            await self.repo.delete_idempotency_record(existing.id)
            await self.session.flush()

        expires_at = now + timedelta(hours=settings.idempotency_ttl_hours)
        try:
            record: IdempotencyRecord = await self.repo.create_idempotency_record(
                business_id=business_id,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                status="processing",
                expires_at=expires_at,
            )
        except IntegrityError as exc:
            await self.session.rollback()
            reread = await self.repo.get_idempotency_for_update(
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
                return StockAdjustmentResponse.model_validate(reread.response_payload)
            raise ConflictError(
                message="Duplicate concurrent idempotency request.",
                code="IDEMPOTENCY_CONFLICT",
            ) from exc

        try:
            if payload.operation == StockOperation.ADD_STOCK:
                result = await self.add_stock(
                    business_id=business_id,
                    user_id=user_id,
                    product_id=payload.product_id,
                    quantity=payload.quantity,
                    unit_code=payload.unit_code.value,
                    unit_cost=payload.unit_cost,
                    reason_code=payload.reason_code or StockReasonCode.RESTOCK,
                    reason_note=payload.reason_note or payload.reason,
                    reason=payload.reason,
                    commit=False,
                )
            elif payload.operation == StockOperation.REMOVE_STOCK:
                if payload.reason_code == StockReasonCode.ENTRY_MISTAKE:
                    from app.modules.sales.service import SaleService

                    result = await SaleService(self.session).correct_entry_mistake_sales_and_stock(
                        business_id=business_id,
                        user_id=user_id,
                        product_id=payload.product_id,
                        quantity=payload.quantity,
                        unit_code=payload.unit_code.value,
                        reason_note=payload.reason_note or payload.reason,
                        commit=False,
                    )
                else:
                    result = await self.remove_stock(
                        business_id=business_id,
                        user_id=user_id,
                        product_id=payload.product_id,
                        quantity=payload.quantity,
                        unit_code=payload.unit_code.value,
                        reason_code=payload.reason_code,
                        reason_note=payload.reason_note or payload.reason,
                        reason=payload.reason,
                        commit=False,
                    )
            else:
                if payload.reason_code == StockReasonCode.ENTRY_MISTAKE:
                    from app.modules.sales.service import SaleService

                    product = await self._lock_active_product_and_check_unit(
                        business_id=business_id,
                        product_id=payload.product_id,
                        unit_code=payload.unit_code.value,
                    )
                    correction_quantity = Decimal(product.current_stock) - payload.quantity
                else:
                    correction_quantity = Decimal("0")
                if correction_quantity > Decimal("0"):
                    result = await SaleService(
                        self.session
                    ).correct_entry_mistake_sales_and_stock(
                        business_id=business_id,
                        user_id=user_id,
                        product_id=payload.product_id,
                        quantity=correction_quantity,
                        unit_code=payload.unit_code.value,
                        reason_note=payload.reason_note or payload.reason,
                        commit=False,
                    )
                else:
                    result = await self.set_stock(
                        business_id=business_id,
                        user_id=user_id,
                        product_id=payload.product_id,
                        target_stock=payload.quantity,
                        unit_code=payload.unit_code.value,
                        unit_cost=payload.unit_cost,
                        reason_code=payload.reason_code,
                        reason_note=payload.reason_note or payload.reason,
                        reason=payload.reason,
                        commit=False,
                    )

            record.status = "completed"
            record.response_payload = result.model_dump(mode="json")
            await self.session.commit()
            return result
        except Exception:
            await self.session.rollback()
            raise

    async def check_stock(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
    ) -> Product:
        product = await self.product_repo.get_by_id(
            business_id=business_id,
            product_id=product_id,
        )
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
        return product

    async def get_low_stock(self, business_id: uuid.UUID) -> list[LowStockItemResponse]:
        products = await self.repo.get_low_stock_products(business_id)
        return [
            LowStockItemResponse(
                product_id=p.id,
                name=p.name,
                category=p.category,
                unit_code=p.unit_code,
                current_stock=Decimal(p.current_stock),
                low_stock_threshold=Decimal(p.low_stock_threshold or 0),
            )
            for p in products
        ]

    async def get_inventory_summary(self, business_id: uuid.UUID) -> InventorySummaryResponse:
        counts, unit_rows = await self.repo.get_summary_aggregates(business_id)
        return InventorySummaryResponse(
            total_products=counts["total_products"],
            active_products=counts["active_products"],
            inactive_products=counts["inactive_products"],
            low_stock_count=counts["low_stock_count"],
            out_of_stock_count=counts["out_of_stock_count"],
            totals_by_unit=[
                UnitStockBucket(unit_code=u, product_count=cnt, total_stock=total)
                for u, cnt, total in unit_rows
            ],
        )

    async def get_stock_movements(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID | None = None,
        movement_type: MovementType | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[StockMovementResponse]:
        rows, total = await self.repo.list_movements(
            business_id=business_id,
            product_id=product_id,
            movement_type=movement_type.value if movement_type else None,
            page=page,
            page_size=page_size,
        )
        items = [
            StockMovementResponse(
                id=mov.id,
                business_id=mov.business_id,
                product_id=mov.product_id,
                product_name=prod_name,
                unit_code=unit_code,
                user_id=mov.user_id,
                voice_command_id=mov.voice_command_id,
                movement_type=MovementType(mov.movement_type),
                quantity_change=Decimal(mov.quantity_change),
                previous_stock=Decimal(mov.previous_stock),
                new_stock=Decimal(mov.new_stock),
                reason=mov.reason,
                created_at=mov.created_at,
            )
            for mov, prod_name, unit_code in rows
        ]
        return PaginatedResponse[StockMovementResponse](
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )
