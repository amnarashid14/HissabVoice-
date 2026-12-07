"""Transaction-safe InventoryService with Decimal precision, locking, and idempotency."""

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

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
from app.modules.products.models import Product
from app.modules.products.repository import ProductRepository
from app.shared.enums import MovementType, StockOperation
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

    async def _lock_active_product_and_check_unit(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
        unit_code: str,
    ) -> Product:
        product = await self.product_repo.get_by_id_for_update(
            business_id=business_id,
            product_id=product_id,
        )
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
        if not product.is_active:
            raise BadRequestError(
                message="Inactive products cannot receive stock operations.",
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
        reason: str | None = None,
        voice_command_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> StockAdjustmentResponse:
        if quantity <= Decimal("0"):
            raise ValidationAppError(
                message="Quantity must be strictly positive when adding stock.",
                code="INVALID_QUANTITY",
            )

        product = await self._lock_active_product_and_check_unit(
            business_id=business_id,
            product_id=product_id,
            unit_code=unit_code,
        )
        previous_stock = Decimal(product.current_stock)
        new_stock = previous_stock + quantity
        product.current_stock = new_stock

        movement = await self.repo.create_movement(
            business_id=business_id,
            product_id=product.id,
            user_id=user_id,
            voice_command_id=voice_command_id,
            movement_type=MovementType.STOCK_IN.value,
            quantity_change=quantity,
            previous_stock=previous_stock,
            new_stock=new_stock,
            reason=reason,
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
        reason: str | None = None,
        voice_command_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> StockAdjustmentResponse:
        if quantity <= Decimal("0"):
            raise ValidationAppError(
                message="Quantity must be strictly positive when removing stock.",
                code="INVALID_QUANTITY",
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
        product.current_stock = new_stock

        movement = await self.repo.create_movement(
            business_id=business_id,
            product_id=product.id,
            user_id=user_id,
            voice_command_id=voice_command_id,
            movement_type=MovementType.STOCK_OUT.value,
            quantity_change=quantity_change,
            previous_stock=previous_stock,
            new_stock=new_stock,
            reason=reason,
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
        reason: str | None = None,
        voice_command_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> StockAdjustmentResponse:
        if target_stock < Decimal("0"):
            raise ValidationAppError(
                message="Target stock cannot be negative.",
                code="NEGATIVE_STOCK_PROHIBITED",
            )

        product = await self._lock_active_product_and_check_unit(
            business_id=business_id,
            product_id=product_id,
            unit_code=unit_code,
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
        product.current_stock = target_stock

        movement = await self.repo.create_movement(
            business_id=business_id,
            product_id=product.id,
            user_id=user_id,
            voice_command_id=voice_command_id,
            movement_type=MovementType.STOCK_SET.value,
            quantity_change=quantity_change,
            previous_stock=previous_stock,
            new_stock=target_stock,
            reason=reason,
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
                    reason=payload.reason,
                    commit=False,
                )
            elif payload.operation == StockOperation.REMOVE_STOCK:
                result = await self.remove_stock(
                    business_id=business_id,
                    user_id=user_id,
                    product_id=payload.product_id,
                    quantity=payload.quantity,
                    unit_code=payload.unit_code.value,
                    reason=payload.reason,
                    commit=False,
                )
            else:
                result = await self.set_stock(
                    business_id=business_id,
                    user_id=user_id,
                    product_id=payload.product_id,
                    target_stock=payload.quantity,
                    unit_code=payload.unit_code.value,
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
