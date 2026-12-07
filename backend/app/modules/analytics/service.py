"""AnalyticsService producing overview, low-stock, and unit-safe movement reports."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.analytics.repository import AnalyticsRepository
from app.modules.analytics.schemas import (
    AnalyticsOverviewResponse,
    CommandStatsSummary,
    MovementReportBucket,
    MovementReportResponse,
)
from app.modules.inventory.schemas import LowStockItemResponse
from app.modules.inventory.service import InventoryService
from app.shared.enums import MovementType


class AnalyticsService:
    """Provides unit-safe inventory and command analytics."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = AnalyticsRepository(session)
        self.inventory_service = InventoryService(session)

    async def get_overview(self, business_id: uuid.UUID) -> AnalyticsOverviewResponse:
        inventory_summary = await self.inventory_service.get_inventory_summary(business_id)
        cmd_stats = await self.repo.get_command_stats(business_id)
        recent_count = await self.repo.count_movements_since(
            business_id=business_id,
            days=30,
        )
        return AnalyticsOverviewResponse(
            inventory=inventory_summary,
            commands=CommandStatsSummary(**cmd_stats),
            movements_last_30_days=recent_count,
        )

    async def get_low_stock_report(
        self, business_id: uuid.UUID
    ) -> list[LowStockItemResponse]:
        return await self.inventory_service.get_low_stock(business_id)

    async def get_movement_report(
        self,
        business_id: uuid.UUID,
        *,
        days: int = 30,
        limit: int = 20,
    ) -> MovementReportResponse:
        bucket_rows = await self.repo.get_movement_buckets_by_unit(
            business_id=business_id,
            days=days,
        )
        recent = await self.inventory_service.get_stock_movements(
            business_id=business_id,
            page=1,
            page_size=limit,
        )
        return MovementReportResponse(
            days=days,
            buckets=[
                MovementReportBucket(
                    movement_type=MovementType(m_type),
                    unit_code=unit_code,
                    movement_count=cnt,
                    net_quantity_change=net,
                    total_absolute_quantity=abs_total,
                )
                for m_type, unit_code, cnt, net, abs_total in bucket_rows
            ],
            recent_movements=recent.items,
        )
