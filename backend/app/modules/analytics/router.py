"""HTTP routes for analytics overview, low-stock, and movement reports."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_business_context
from app.database.connection import get_db_session
from app.modules.analytics.schemas import (
    AnalyticsOverviewResponse,
    MovementReportResponse,
)
from app.modules.analytics.service import AnalyticsService
from app.modules.business.service import BusinessContext
from app.modules.inventory.schemas import LowStockItemResponse

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get(
    "/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Get business-scoped inventory and command overview",
)
async def get_analytics_overview(
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> AnalyticsOverviewResponse:
    service = AnalyticsService(session)
    return await service.get_overview(context.business.id)


@router.get(
    "/low-stock",
    response_model=list[LowStockItemResponse],
    summary="Get low-stock report for active products",
)
async def get_low_stock_analytics(
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> list[LowStockItemResponse]:
    service = AnalyticsService(session)
    return await service.get_low_stock_report(context.business.id)


@router.get(
    "/movements",
    response_model=MovementReportResponse,
    summary="Get unit-grouped stock movement report and recent movements",
)
async def get_movement_analytics(
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=20, ge=1, le=100),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> MovementReportResponse:
    service = AnalyticsService(session)
    return await service.get_movement_report(
        context.business.id,
        days=days,
        limit=limit,
    )
