"""HTTP routes for inventory stock adjustments, summaries, low-stock, and movements."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_current_business_context,
    get_current_user,
    get_response_language,
    require_business_roles,
)
from app.database.connection import get_db_session
from app.modules.auth.models import User
from app.modules.business.service import BusinessContext
from app.modules.commands.schemas import CommandResponse
from app.modules.commands.service import CommandOrchestrationService
from app.modules.inventory.schemas import (
    InventorySummaryResponse,
    LowStockItemResponse,
    StockAdjustmentRequest,
    StockMovementResponse,
)
from app.modules.inventory.service import InventoryService
from app.shared.enums import BusinessRole, MovementType
from app.shared.schemas import PaginatedResponse

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.post("/preview", response_model=CommandResponse)
async def preview_stock_adjustment(
    payload: StockAdjustmentRequest,
    response_language: str = Depends(get_response_language),
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(require_business_roles(BusinessRole.OWNER)),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    return await CommandOrchestrationService(session).prepare_stock_adjustment_preview(
        context=context,
        user_id=current_user.id,
        payload=payload,
        response_language=response_language,
    )


@router.post(
    "/adjustments",
    response_model=CommandResponse,
    summary="Preview a stock adjustment for explicit review and Save",
)
async def adjust_stock(
    payload: StockAdjustmentRequest,
    response_language: str = Depends(get_response_language),
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(require_business_roles(BusinessRole.OWNER)),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    return await CommandOrchestrationService(session).prepare_stock_adjustment_preview(
        context=context,
        user_id=current_user.id,
        payload=payload,
        response_language=response_language,
    )


@router.get(
    "/summary",
    response_model=InventorySummaryResponse,
    summary="Get inventory summary grouped by unit without mixing incompatible units",
)
async def get_inventory_summary(
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> InventorySummaryResponse:
    service = InventoryService(session)
    return await service.get_inventory_summary(context.business.id)


@router.get(
    "/low-stock",
    response_model=list[LowStockItemResponse],
    summary="List active products at or below their low-stock threshold",
)
async def get_low_stock(
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> list[LowStockItemResponse]:
    service = InventoryService(session)
    return await service.get_low_stock(context.business.id)


@router.get(
    "/movements",
    response_model=PaginatedResponse[StockMovementResponse],
    summary="List immutable stock movement history for the current business",
)
async def get_stock_movements(
    product_id: uuid.UUID | None = Query(default=None),
    movement_type: MovementType | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedResponse[StockMovementResponse]:
    service = InventoryService(session)
    return await service.get_stock_movements(
        business_id=context.business.id,
        product_id=product_id,
        movement_type=movement_type,
        page=page,
        page_size=page_size,
    )
