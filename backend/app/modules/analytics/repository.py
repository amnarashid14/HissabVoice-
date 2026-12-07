"""Database repository for unit-safe analytics queries."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.commands.models import VoiceCommand
from app.modules.inventory.models import StockMovement
from app.modules.products.models import Product
from app.shared.enums import CommandStatus


class AnalyticsRepository:
    """Read-only analytical aggregations scoped strictly by business_id."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_command_stats(self, business_id: uuid.UUID) -> dict[str, int]:
        stmt = select(
            func.count(VoiceCommand.id).label("total_commands"),
            func.coalesce(
                func.sum(case((VoiceCommand.status == CommandStatus.EXECUTED.value, 1), else_=0)),
                0,
            ).label("executed_commands"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            VoiceCommand.status.in_(
                                [
                                    CommandStatus.NEEDS_CLARIFICATION.value,
                                    CommandStatus.AWAITING_CONFIRMATION.value,
                                ]
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("pending_commands"),
            func.coalesce(
                func.sum(case((VoiceCommand.status == CommandStatus.FAILED.value, 1), else_=0)),
                0,
            ).label("failed_commands"),
            func.coalesce(
                func.sum(case((VoiceCommand.status == CommandStatus.CANCELLED.value, 1), else_=0)),
                0,
            ).label("cancelled_commands"),
        ).where(VoiceCommand.business_id == business_id)

        row = (await self.session.execute(stmt)).one()
        return {
            "total_commands": int(row.total_commands or 0),
            "executed_commands": int(row.executed_commands or 0),
            "pending_commands": int(row.pending_commands or 0),
            "failed_commands": int(row.failed_commands or 0),
            "cancelled_commands": int(row.cancelled_commands or 0),
        }

    async def count_movements_since(
        self,
        *,
        business_id: uuid.UUID,
        days: int = 30,
    ) -> int:
        cutoff = datetime.now(UTC) - timedelta(days=days)
        stmt = select(func.count(StockMovement.id)).where(
            StockMovement.business_id == business_id,
            StockMovement.created_at >= cutoff,
        )
        return int((await self.session.execute(stmt)).scalar_one())

    async def get_movement_buckets_by_unit(
        self,
        *,
        business_id: uuid.UUID,
        days: int = 30,
    ) -> list[tuple[str, str, int, Decimal, Decimal]]:
        cutoff = datetime.now(UTC) - timedelta(days=days)
        stmt = (
            select(
                StockMovement.movement_type,
                Product.unit_code,
                func.count(StockMovement.id),
                func.coalesce(func.sum(StockMovement.quantity_change), Decimal("0")),
                func.coalesce(func.sum(func.abs(StockMovement.quantity_change)), Decimal("0")),
            )
            .join(
                Product,
                (Product.id == StockMovement.product_id)
                & (Product.business_id == StockMovement.business_id),
            )
            .where(
                StockMovement.business_id == business_id,
                StockMovement.created_at >= cutoff,
            )
            .group_by(StockMovement.movement_type, Product.unit_code)
            .order_by(Product.unit_code.asc(), StockMovement.movement_type.asc())
        )
        rows = (await self.session.execute(stmt)).all()
        return [
            (str(m_type), str(unit_code), int(cnt), Decimal(str(net)), Decimal(str(abs_total)))
            for m_type, unit_code, cnt, net, abs_total in rows
        ]
