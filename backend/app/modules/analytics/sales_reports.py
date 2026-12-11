"""Deterministic daily, weekly, and monthly sales analysis."""

import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_business_context
from app.database.connection import get_db_session
from app.modules.business.service import BusinessContext
from app.modules.inventory.models import StockMovement
from app.modules.products.models import Product, ProductCostVersion
from app.modules.sales.models import Sale, SaleCostAllocation
from app.shared.enums import BusinessRole

router = APIRouter(prefix="/reports", tags=["reports"])


class ProductSalesMetric(BaseModel):
    product_id: uuid.UUID
    name_ur: str
    name_en: str
    unit_code: str
    units_sold: Decimal
    revenue: Decimal
    previous_units_sold: Decimal
    previous_revenue: Decimal
    current_stock: Decimal
    restock_count: int
    stockout_count: int
    sellable_availability_days: Decimal | None
    sales_per_sellable_day: Decimal | None
    performance_label: Literal["fast", "slow", "insufficient_data"]
    days_to_sell_current_stock: Decimal | None
    gross_profit: Decimal | None
    inventory_return: Decimal | None
    cost_data_complete: bool


class ReportDailyTotal(BaseModel):
    date: date
    units_by_unit: dict[str, Decimal]
    revenue: Decimal


class SalesReportResponse(BaseModel):
    period_type: str
    period_start: date
    period_end: date
    timezone: str
    currency: str
    units_sold_by_unit: dict[str, Decimal]
    total_revenue: Decimal
    daily_totals: list[ReportDailyTotal]
    products: list[ProductSalesMetric]
    prepared_at: datetime


def _period_bounds(period_type: str, selected: date) -> tuple[date, date]:
    if period_type == "daily":
        return selected, selected
    if period_type == "weekly":
        start = selected - timedelta(days=selected.weekday())
        return start, start + timedelta(days=6)
    start = selected.replace(day=1)
    following = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    return start, following - timedelta(days=1)


def _previous_bounds(period_type: str, start: date, end: date) -> tuple[date, date]:
    previous_end = start - timedelta(days=1)
    if period_type == "monthly":
        return previous_end.replace(day=1), previous_end
    days = (end - start).days + 1
    return previous_end - timedelta(days=days - 1), previous_end


def _availability_metrics(
    movements: list[StockMovement], *, start: datetime, end: datetime
) -> tuple[Decimal | None, int]:
    """Measure positive-stock time and stockout transitions from the movement ledger."""
    if not movements:
        return None, 0
    movements.sort(key=lambda movement: (movement.created_at, movement.id.int))
    before = [movement for movement in movements if movement.created_at < start]
    inside = [movement for movement in movements if start <= movement.created_at < end]
    state = (
        Decimal(before[-1].new_stock)
        if before
        else Decimal(movements[0].previous_stock)
    )
    cursor = start
    available_seconds = Decimal("0")
    stockouts = 0
    for movement in inside:
        if state > 0:
            elapsed = max(0.0, (movement.created_at - cursor).total_seconds())
            available_seconds += Decimal(str(elapsed))
        if Decimal(movement.previous_stock) > 0 and Decimal(movement.new_stock) == 0:
            stockouts += 1
        state = Decimal(movement.new_stock)
        cursor = movement.created_at
    if state > 0:
        elapsed = max(0.0, (end - cursor).total_seconds())
        available_seconds += Decimal(str(elapsed))
    available_days = available_seconds / Decimal("86400")
    return available_days, stockouts


def _average_stock_quantity(
    movements: list[StockMovement], *, start: datetime, end: datetime
) -> Decimal | None:
    """Time-weighted average on-hand quantity over [start, end) from the movement ledger."""
    if not movements or end <= start:
        return None
    ordered = sorted(movements, key=lambda movement: (movement.created_at, movement.id.int))
    before = [movement for movement in ordered if movement.created_at < start]
    inside = [movement for movement in ordered if start <= movement.created_at < end]
    if not before and not inside:
        return None
    # A product first stocked inside the period is averaged from that moment, not from the
    # period start, so a new product's GMROI is not inflated by days it did not exist.
    observed_from = start if before else inside[0].created_at
    if end - observed_from < timedelta(days=1):
        return None  # too short to be a meaningful average
    state = Decimal(before[-1].new_stock) if before else Decimal("0")
    cursor = observed_from
    weighted = Decimal("0")
    for movement in inside:
        weighted += state * Decimal(str((movement.created_at - cursor).total_seconds()))
        state = Decimal(movement.new_stock)
        cursor = movement.created_at
    weighted += state * Decimal(str((end - cursor).total_seconds()))
    return weighted / Decimal(str((end - observed_from).total_seconds()))


def _weighted_unit_cost(versions: list[ProductCostVersion]) -> Decimal | None:
    """Quantity-weighted unit cost of received layers; None if any layer lacks a cost."""
    if not versions or any(version.unit_cost is None for version in versions):
        return None
    received = sum((Decimal(version.quantity_received) for version in versions), Decimal("0"))
    if received <= 0:
        return None
    total = sum(
        (Decimal(version.unit_cost) * Decimal(version.quantity_received) for version in versions),
        Decimal("0"),
    )
    return total / received


@router.get("", response_model=SalesReportResponse, summary="Get deterministic sales analysis")
async def get_sales_report(
    period_type: str = Query(default="weekly", pattern="^(daily|weekly|monthly)$"),
    period_date: date | None = None,
    week_start: str | None = Query(default=None, pattern="^(monday|saturday)$"),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> SalesReportResponse:
    """Return current and prior period performance grouped by product family."""
    try:
        timezone = ZoneInfo(context.business.timezone or "Asia/Karachi")
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(status_code=422, detail="Business timezone is invalid.") from exc
    # Use the owner's saved reporting calendar unless this request explicitly overrides it.
    effective_week_start = week_start or context.business.report_week_start or "monday"
    selected = period_date or datetime.now(timezone).date()
    if period_type == "weekly" and effective_week_start == "saturday":
        shift = (selected.weekday() - 5) % 7
        start = selected - timedelta(days=shift)
        end = start + timedelta(days=6)
    else:
        start, end = _period_bounds(period_type, selected)
    previous_start, previous_end = _previous_bounds(period_type, start, end)
    period_start = datetime.combine(start, time.min, tzinfo=timezone).astimezone(
        ZoneInfo("UTC")
    )
    period_end_exclusive = datetime.combine(
        end + timedelta(days=1), time.min, tzinfo=timezone
    ).astimezone(ZoneInfo("UTC"))
    prior_start = datetime.combine(previous_start, time.min, tzinfo=timezone).astimezone(
        ZoneInfo("UTC")
    )
    products_result = await session.execute(
        select(Product).where(Product.business_id == context.business.id)
    )
    products = list(products_result.scalars().all())
    sales_result = await session.execute(
        select(Sale)
        .where(
            Sale.business_id == context.business.id,
            Sale.quantity > Decimal("0"),
            Sale.created_at >= prior_start,
            Sale.created_at < period_end_exclusive,
        )
        .order_by(Sale.created_at.asc())
    )
    sales = list(sales_result.scalars().all())
    allocation_result = await session.execute(
        select(SaleCostAllocation)
        .join(Sale, Sale.id == SaleCostAllocation.sale_id)
        .where(
            Sale.business_id == context.business.id,
            Sale.created_at >= period_start,
            Sale.created_at < period_end_exclusive,
        )
    )
    allocations = list(allocation_result.scalars().all())
    restock_result = await session.execute(
        select(StockMovement.product_id, func.count(StockMovement.id))
        .where(
            StockMovement.business_id == context.business.id,
            StockMovement.reason_code == "restock",
            StockMovement.created_at >= period_start,
            StockMovement.created_at < period_end_exclusive,
        )
        .group_by(StockMovement.product_id)
    )
    restock_counts = {product_id: count for product_id, count in restock_result.all()}
    movement_result = await session.execute(
        select(StockMovement)
        .where(
            StockMovement.business_id == context.business.id,
            StockMovement.created_at < period_end_exclusive,
        )
        .order_by(StockMovement.created_at.asc(), StockMovement.id.asc())
    )
    cost_version_result = await session.execute(
        select(ProductCostVersion).where(
            ProductCostVersion.business_id == context.business.id,
            ProductCostVersion.created_at < period_end_exclusive,
        )
    )
    cost_versions_by_product: dict[uuid.UUID, list[ProductCostVersion]] = {}
    for version in cost_version_result.scalars().all():
        cost_versions_by_product.setdefault(version.product_id, []).append(version)
    movements_by_product: dict[uuid.UUID, list[StockMovement]] = {}
    for movement in movement_result.scalars().all():
        movements_by_product.setdefault(movement.product_id, []).append(movement)
    cost_by_sale: dict[uuid.UUID, Decimal | None] = {}
    cost_quantity_by_sale: dict[uuid.UUID, Decimal] = {}
    for allocation in allocations:
        cost_quantity_by_sale[allocation.sale_id] = (
            cost_quantity_by_sale.get(allocation.sale_id, Decimal("0"))
            + Decimal(allocation.quantity)
        )
        previous = cost_by_sale.get(allocation.sale_id, Decimal("0"))
        if allocation.total_cost is None or previous is None:
            cost_by_sale[allocation.sale_id] = None
        else:
            cost_by_sale[allocation.sale_id] = previous + Decimal(allocation.total_cost)

    current_sales: dict[uuid.UUID, list[Sale]] = {}
    prior_sales: dict[uuid.UUID, list[Sale]] = {}
    for sale in sales:
        target = (
            current_sales
            if period_start <= sale.created_at < period_end_exclusive
            else prior_sales
        )
        target.setdefault(sale.product_id, []).append(sale)

    daily_data: dict[date, dict[str, Decimal]] = {}
    for sale in sales:
        if not period_start <= sale.created_at < period_end_exclusive:
            continue
        sale_day = sale.created_at.astimezone(timezone).date()
        day_bucket = daily_data.setdefault(sale_day, {})
        day_bucket[sale.unit_code] = day_bucket.get(sale.unit_code, Decimal("0")) + Decimal(
            sale.quantity
        )

    can_view_cost = context.membership.role in (
        BusinessRole.OWNER.value,
        BusinessRole.MANAGER.value,
    )
    metrics: list[ProductSalesMetric] = []
    for product in products:
        product_sales = current_sales.get(product.id, [])
        old_sales = prior_sales.get(product.id, [])
        units = sum((Decimal(sale.quantity) for sale in product_sales), Decimal("0"))
        revenue = sum((Decimal(sale.total_amount) for sale in product_sales), Decimal("0"))
        old_units = sum((Decimal(sale.quantity) for sale in old_sales), Decimal("0"))
        old_revenue = sum((Decimal(sale.total_amount) for sale in old_sales), Decimal("0"))
        cogs_complete = bool(product_sales) and all(
            sale.id in cost_by_sale
            and cost_by_sale[sale.id] is not None
            and cost_quantity_by_sale.get(sale.id, Decimal("0")) == Decimal(sale.quantity)
            for sale in product_sales
        )
        gross_profit = (
            revenue
            - sum(
                (cost_by_sale[sale.id] or Decimal("0") for sale in product_sales),
                Decimal("0"),
            )
            if cogs_complete
            else None
        )
        availability_days, stockouts = _availability_metrics(
            movements_by_product.get(product.id, []),
            start=period_start,
            end=period_end_exclusive,
        )
        availability_velocity = (
            units / availability_days if availability_days and availability_days > 0 else None
        )
        days_to_sell = (
            Decimal(product.current_stock) / availability_velocity
            if availability_velocity is not None and availability_velocity > 0
            else None
        )
        # Inventory return (GMROI) = gross profit / average inventory value at cost.
        # Average value = time-weighted on-hand quantity x quantity-weighted FIFO layer cost.
        # Unavailable when any cost layer lacks a recorded cost (never uses selling price).
        inventory_return = None
        average_quantity = _average_stock_quantity(
            movements_by_product.get(product.id, []),
            start=period_start,
            end=min(period_end_exclusive, datetime.now(ZoneInfo("UTC"))),
        )
        unit_cost = _weighted_unit_cost(cost_versions_by_product.get(product.id, []))
        if gross_profit is not None and average_quantity is not None and unit_cost is not None:
            average_value = average_quantity * unit_cost
            if average_value > 0:
                inventory_return = (gross_profit / average_value).quantize(Decimal("0.01"))
        if not can_view_cost:
            gross_profit = None
        metrics.append(
            ProductSalesMetric(
                product_id=product.id,
                name_ur=product.name_ur,
                name_en=product.name_en,
                unit_code=product.unit_code,
                units_sold=units,
                revenue=revenue,
                previous_units_sold=old_units,
                previous_revenue=old_revenue,
                current_stock=Decimal(product.current_stock),
                restock_count=restock_counts.get(product.id, 0),
                stockout_count=stockouts,
                sellable_availability_days=availability_days,
                sales_per_sellable_day=availability_velocity,
                performance_label="insufficient_data",
                days_to_sell_current_stock=days_to_sell,
                gross_profit=gross_profit,
                inventory_return=inventory_return if can_view_cost else None,
                cost_data_complete=cogs_complete if can_view_cost else False,
            )
        )
    eligible = [
        metric
        for metric in metrics
        if metric.sellable_availability_days is not None
        and metric.sellable_availability_days >= Decimal("7")
        and metric.units_sold > 0
        and metric.sales_per_sellable_day is not None
    ]
    eligible_rates = sorted(metric.sales_per_sellable_day for metric in eligible)
    if eligible_rates:
        middle = len(eligible_rates) // 2
        median_rate = (
            eligible_rates[middle]
            if len(eligible_rates) % 2
            else (eligible_rates[middle - 1] + eligible_rates[middle]) / Decimal("2")
        )
        for metric in eligible:
            metric.performance_label = (
                "fast" if metric.sales_per_sellable_day >= median_rate else "slow"
            )
    metrics.sort(
        key=lambda metric: (
            metric.performance_label != "insufficient_data",
            metric.sales_per_sellable_day or Decimal("0"),
        ),
        reverse=True,
    )
    currency = context.business.default_currency or "PKR"
    return SalesReportResponse(
        period_type=period_type,
        period_start=start,
        period_end=end,
        timezone=str(timezone),
        currency=currency,
        units_sold_by_unit={
            unit: sum(
                (metric.units_sold for metric in metrics if metric.unit_code == unit),
                Decimal("0"),
            )
            for unit in {metric.unit_code for metric in metrics}
        },
        total_revenue=sum((metric.revenue for metric in metrics), Decimal("0")),
        daily_totals=[
            ReportDailyTotal(
                date=day,
                units_by_unit=daily_data.get(day, {}),
                revenue=sum(
                    (
                        Decimal(sale.total_amount)
                        for sale in sales
                        if sale.created_at.astimezone(timezone).date() == day
                        and period_start <= sale.created_at < period_end_exclusive
                    ),
                    Decimal("0"),
                ),
            )
            for day in (start + timedelta(days=offset) for offset in range((end - start).days + 1))
        ],
        products=metrics,
        prepared_at=datetime.now(ZoneInfo("UTC")),
    )
