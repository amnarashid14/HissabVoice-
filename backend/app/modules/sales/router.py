"""HTTP routes for customer sales and searchable sale history."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_current_business_context,
    get_current_user,
    get_response_language,
)
from app.core.exceptions import BadRequestError
from app.database.connection import get_db_session
from app.modules.auth.models import User
from app.modules.business.service import BusinessContext
from app.modules.commands.schemas import CommandResponse
from app.modules.commands.service import CommandOrchestrationService
from app.modules.sales.schemas import SaleCorrectionRequest, SaleCreateRequest, SaleResponse
from app.modules.sales.service import SaleService
from app.shared.schemas import PaginatedResponse

router = APIRouter(prefix="/sales", tags=["sales"])


@router.post("/preview", response_model=CommandResponse, status_code=201)
async def create_sale(
    payload: SaleCreateRequest,
    response_language: str = Depends(get_response_language),
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    return await CommandOrchestrationService(session).prepare_sale_preview(
        context=context,
        user_id=current_user.id,
        payload=payload,
        response_language=response_language,
    )


@router.post("/{sale_id}/correction", response_model=CommandResponse, status_code=201)
async def preview_sale_correction(
    sale_id: uuid.UUID,
    payload: SaleCorrectionRequest,
    response_language: str = Depends(get_response_language),
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    """Owner-only: preview voiding or reducing a recorded sale. Applied on Save."""
    return await CommandOrchestrationService(session).prepare_sale_correction_preview(
        context=context,
        user_id=current_user.id,
        sale_id=sale_id,
        corrected_quantity=payload.corrected_quantity,
        reason_note=payload.reason_note,
        response_language=response_language,
    )


@router.get("", response_model=PaginatedResponse[SaleResponse])
async def list_sales(
    product_id: uuid.UUID | None = Query(default=None),
    start_at: datetime | None = Query(default=None),
    end_at: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedResponse[SaleResponse]:
    if start_at and end_at and start_at >= end_at:
        raise BadRequestError(
            message="start_at must be earlier than end_at.",
            code="INVALID_SALE_DATE_RANGE",
        )
    items, total = await SaleService(session).list_sales(
        business_id=context.business.id,
        product_id=product_id,
        start_at=start_at,
        end_at=end_at,
        page=page,
        page_size=page_size,
    )
    return PaginatedResponse[SaleResponse](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )
