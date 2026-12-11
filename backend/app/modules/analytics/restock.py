"""Inventory-aware restock recommendations with reviewed stock-in acceptance."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_current_business_context,
    get_current_user,
    get_response_language,
)
from app.core.exceptions import ConflictError, NotFoundError
from app.database.connection import get_db_session
from app.modules.analytics.models import RestockDismissal
from app.modules.auth.models import User
from app.modules.business.service import BusinessContext, BusinessService
from app.modules.commands.schemas import CommandResponse
from app.modules.commands.service import CommandOrchestrationService
from app.modules.products.models import Product
from app.modules.sales.models import Sale
from app.shared.enums import BusinessRole

router = APIRouter(prefix="/restock-suggestions", tags=["restock"])


class RestockSuggestionResponse(BaseModel):
    suggestion_id: uuid.UUID
    product_id: uuid.UUID
    product_name_ur: str
    product_name_en: str
    unit_code: str
    current_stock: Decimal
    low_stock_threshold: Decimal | None
    units_sold_last_28_days: Decimal
    average_daily_sales: Decimal
    target_stock: Decimal
    suggested_quantity: Decimal
    estimated_days_of_stock: Decimal | None
    confidence: Literal["low", "standard"]
    basis: list[str]


class RestockReviewRequest(BaseModel):
    action: Literal["accept", "edit", "dismiss"]
    quantity: Decimal | None = Field(default=None, gt=Decimal("0"))
    unit_cost: Decimal | None = Field(default=None, ge=Decimal("0"))


class RestockReviewResponse(BaseModel):
    action: str
    product_id: uuid.UUID
    dismissed_until: datetime | None = None
    command: CommandResponse | None = None


async def _get_suggestions(
    *, context: BusinessContext, session: AsyncSession
) -> list[RestockSuggestionResponse]:
    now = datetime.now(UTC)
    window_start = now - timedelta(days=28)
    product_result = await session.execute(
        select(Product).where(Product.business_id == context.business.id)
    )
    products = list(product_result.scalars().all())
    sales_result = await session.execute(
        select(Sale).where(
            Sale.business_id == context.business.id,
            Sale.created_at >= window_start,
            Sale.created_at < now,
            Sale.quantity > Decimal("0"),
        )
    )
    sales_by_product: dict[uuid.UUID, list[Sale]] = {}
    for sale in sales_result.scalars().all():
        sales_by_product.setdefault(sale.product_id, []).append(sale)

    dismissal_result = await session.execute(
        select(RestockDismissal).where(
            RestockDismissal.business_id == context.business.id,
            RestockDismissal.dismissed_until > now,
        )
    )
    dismissed_products = {record.product_id for record in dismissal_result.scalars().all()}
    timezone = ZoneInfo(context.business.timezone or "Asia/Karachi")
    output: list[RestockSuggestionResponse] = []
    for product in products:
        if product.id in dismissed_products:
            continue
        if not product.is_active and (
            product.archived_at is None or now - product.archived_at > timedelta(days=30)
        ):
            continue
        sales = sales_by_product.get(product.id, [])
        units_sold = sum((Decimal(sale.quantity) for sale in sales), Decimal("0"))
        velocity = units_sold / Decimal("28")
        current_stock = Decimal(product.current_stock)
        threshold = (
            Decimal(product.low_stock_threshold)
            if product.low_stock_threshold is not None
            else Decimal("0")
        )
        target_stock = max(threshold, velocity * Decimal("7"))
        suggested_quantity = max(Decimal("0"), target_stock - current_stock)
        estimated_days = current_stock / velocity if velocity > 0 else None
        threshold_trigger = (
            product.low_stock_threshold is not None and current_stock <= threshold
        )
        coverage_trigger = estimated_days is not None and estimated_days <= Decimal("7")
        if not (threshold_trigger or coverage_trigger):
            continue
        distinct_sales_days = {
            sale.created_at.astimezone(timezone).date() for sale in sales
        }
        basis = []
        if threshold_trigger:
            basis.append("stock_at_or_below_threshold")
        if coverage_trigger:
            basis.append("estimated_stock_cover_at_most_7_days")
        output.append(
            RestockSuggestionResponse(
                suggestion_id=product.id,
                product_id=product.id,
                product_name_ur=product.name_ur,
                product_name_en=product.name_en,
                unit_code=product.unit_code,
                current_stock=current_stock,
                low_stock_threshold=product.low_stock_threshold,
                units_sold_last_28_days=units_sold,
                average_daily_sales=velocity,
                target_stock=target_stock,
                suggested_quantity=suggested_quantity,
                estimated_days_of_stock=estimated_days,
                confidence="standard" if len(distinct_sales_days) >= 7 else "low",
                basis=basis,
            )
        )
    output.sort(
        key=lambda row: (
            row.confidence == "low",
            row.estimated_days_of_stock or Decimal("999999"),
        )
    )
    return output


@router.get("", response_model=list[RestockSuggestionResponse])
async def list_restock_suggestions(
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> list[RestockSuggestionResponse]:
    return await _get_suggestions(context=context, session=session)


@router.post("/{suggestion_id}/review", response_model=RestockReviewResponse)
async def review_restock_suggestion(
    suggestion_id: uuid.UUID,
    payload: RestockReviewRequest,
    response_language: str = Depends(get_response_language),
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> RestockReviewResponse:
    allowed_roles = (
        (BusinessRole.OWNER, BusinessRole.MANAGER)
        if payload.action == "dismiss"
        else (BusinessRole.OWNER,)
    )
    BusinessService.validate_role(context.membership, allowed_roles)
    product_result = await session.execute(
        select(Product).where(
            Product.business_id == context.business.id,
            Product.id == suggestion_id,
        )
    )
    product = product_result.scalar_one_or_none()
    if product is None:
        raise NotFoundError(message="Restock suggestion not found.", code="SUGGESTION_NOT_FOUND")

    if payload.action == "dismiss":
        existing_result = await session.execute(
            select(RestockDismissal)
            .where(
                RestockDismissal.business_id == context.business.id,
                RestockDismissal.product_id == product.id,
            )
            .with_for_update()
        )
        existing = existing_result.scalar_one_or_none()
        until = datetime.now(UTC) + timedelta(days=7)
        if existing is None:
            session.add(
                RestockDismissal(
                    business_id=context.business.id,
                    product_id=product.id,
                    dismissed_until=until,
                )
            )
        else:
            existing.dismissed_until = until
        await session.commit()
        return RestockReviewResponse(
            action="dismissed", product_id=product.id, dismissed_until=until
        )

    suggestions = await _get_suggestions(context=context, session=session)
    suggestion = next((item for item in suggestions if item.product_id == product.id), None)
    if suggestion is None:
        raise ConflictError(
            message="This product no longer needs the suggested restock. Refresh suggestions.",
            code="SUGGESTION_STALE",
        )
    if payload.unit_cost is None:
        raise HTTPException(status_code=422, detail="Enter the per-unit purchase cost.")
    if payload.action == "edit" and payload.quantity is None:
        raise HTTPException(status_code=422, detail="Enter the revised restock quantity.")
    quantity = (
        payload.quantity
        if payload.quantity is not None
        else suggestion.suggested_quantity
    )
    if quantity <= 0:
        raise ConflictError(
            message="Suggested restock quantity is zero; no stock-in is needed.",
            code="RESTOCK_NOT_NEEDED",
        )

    command = await CommandOrchestrationService(session).prepare_restock_preview(
        context=context,
        user_id=current_user.id,
        product_id=product.id,
        quantity=quantity,
        unit_cost=payload.unit_cost,
        response_language=response_language,
    )
    return RestockReviewResponse(action=payload.action, product_id=product.id, command=command)
