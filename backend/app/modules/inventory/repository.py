"""Database repository for immutable stock movements, summaries, and idempotency."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import case, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.inventory.models import IdempotencyRecord, StockMovement
from app.modules.products.models import Product


class InventoryRepository:
    """Data access layer for inventory balances, stock movements, and idempotency."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_movement(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
        user_id: uuid.UUID,
        voice_command_id: uuid.UUID | None,
        movement_type: str,
        quantity_change: Decimal,
        previous_stock: Decimal,
        new_stock: Decimal,
        reason: str | None = None,
        reason_code: str | None = None,
        reason_note: str | None = None,
    ) -> StockMovement:
        movement = StockMovement(
            business_id=business_id,
            product_id=product_id,
            user_id=user_id,
            voice_command_id=voice_command_id,
            movement_type=movement_type,
            quantity_change=quantity_change,
            previous_stock=previous_stock,
            new_stock=new_stock,
            reason=reason,
            reason_code=reason_code,
            reason_note=reason_note,
        )
        self.session.add(movement)
        await self.session.flush()
        return movement

    async def get_low_stock_products(self, business_id: uuid.UUID) -> list[Product]:
        stmt = (
            select(Product)
            .where(
                Product.business_id == business_id,
                Product.is_active.is_(True),
                Product.low_stock_threshold.is_not(None),
                Product.current_stock <= Product.low_stock_threshold,
            )
            .order_by(Product.current_stock.asc(), Product.name.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_summary_aggregates(
        self, business_id: uuid.UUID
    ) -> tuple[dict[str, int], list[tuple[str, int, Decimal]]]:
        counts_stmt = select(
            func.count(Product.id).label("total_products"),
            func.coalesce(
                func.sum(case((Product.is_active.is_(True), 1), else_=0)),
                0,
            ).label("active_products"),
            func.coalesce(
                func.sum(case((Product.is_active.is_(False), 1), else_=0)),
                0,
            ).label("inactive_products"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Product.is_active.is_(True))
                            & (Product.low_stock_threshold.is_not(None))
                            & (Product.current_stock <= Product.low_stock_threshold),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("low_stock_count"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Product.is_active.is_(True)) & (Product.current_stock == 0),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("out_of_stock_count"),
        ).where(Product.business_id == business_id)

        counts_row = (await self.session.execute(counts_stmt)).one()

        unit_stmt = (
            select(
                Product.unit_code,
                func.count(Product.id),
                func.coalesce(func.sum(Product.current_stock), Decimal("0")),
            )
            .where(Product.business_id == business_id, Product.is_active.is_(True))
            .group_by(Product.unit_code)
            .order_by(Product.unit_code.asc())
        )
        unit_rows = [
            (str(unit_code), int(cnt), Decimal(str(total)))
            for unit_code, cnt, total in (await self.session.execute(unit_stmt)).all()
        ]
        return {
            "total_products": int(counts_row.total_products or 0),
            "active_products": int(counts_row.active_products or 0),
            "inactive_products": int(counts_row.inactive_products or 0),
            "low_stock_count": int(counts_row.low_stock_count or 0),
            "out_of_stock_count": int(counts_row.out_of_stock_count or 0),
        }, unit_rows

    async def list_movements(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID | None = None,
        movement_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[StockMovement, str, str]], int]:
        filters = [StockMovement.business_id == business_id]
        if product_id is not None:
            filters.append(StockMovement.product_id == product_id)
        if movement_type is not None:
            filters.append(StockMovement.movement_type == movement_type)

        total = int(
            (
                await self.session.execute(
                    select(func.count(StockMovement.id)).where(*filters)
                )
            ).scalar_one()
        )

        stmt = (
            select(StockMovement, Product.name, Product.unit_code)
            .join(
                Product,
                (Product.id == StockMovement.product_id)
                & (Product.business_id == StockMovement.business_id),
            )
            .where(*filters)
            .order_by(StockMovement.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = [
            (mov, str(prod_name), str(unit_code))
            for mov, prod_name, unit_code in (await self.session.execute(stmt)).all()
        ]
        return rows, total

    async def get_idempotency_for_update(
        self,
        *,
        business_id: uuid.UUID,
        idempotency_key: str,
    ) -> IdempotencyRecord | None:
        result = await self.session.execute(
            select(IdempotencyRecord)
            .where(
                IdempotencyRecord.business_id == business_id,
                IdempotencyRecord.idempotency_key == idempotency_key,
            )
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def delete_idempotency_record(self, record_id: uuid.UUID) -> None:
        await self.session.execute(
            delete(IdempotencyRecord).where(IdempotencyRecord.id == record_id)
        )

    async def create_idempotency_record(
        self,
        *,
        business_id: uuid.UUID,
        idempotency_key: str,
        request_hash: str,
        status: str,
        expires_at: datetime,
        response_payload: dict[str, Any] | None = None,
    ) -> IdempotencyRecord:
        record = IdempotencyRecord(
            business_id=business_id,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            status=status,
            expires_at=expires_at,
            response_payload=response_payload,
        )
        self.session.add(record)
        await self.session.flush()
        return record
