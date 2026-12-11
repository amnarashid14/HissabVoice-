"""Scheduled weekly analysis: saved report snapshots, restock suggestions, Urdu summary.

After a business's reporting week closes (Monday-Sunday by default, Saturday-Friday as the
alternate), the job computes the deterministic sales report and restock suggestions at
owner level, adds an Urdu explanation, and stores one ``report_runs`` row. Reads are
role-filtered, so staff never see cost or inventory-return figures.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.logging import get_logger
from app.modules.analytics.report_models import ReportRun
from app.modules.business.models import Business
from app.modules.business.service import BusinessContext
from app.shared.enums import BusinessRole

logger = get_logger(__name__)

COST_FIELDS = ("gross_profit", "inventory_return")


def business_timezone(business: Business) -> ZoneInfo:
    try:
        return ZoneInfo(business.timezone or "Asia/Karachi")
    except ZoneInfoNotFoundError:
        try:
            return ZoneInfo("Asia/Karachi")
        except ZoneInfoNotFoundError:
            return ZoneInfo("UTC")


def last_closed_week(today: date, week_start: str) -> tuple[date, date]:
    """Return (start, end) of the most recent fully closed reporting week."""
    first_weekday = 5 if week_start == "saturday" else 0
    current_start = today - timedelta(days=(today.weekday() - first_weekday) % 7)
    start = current_start - timedelta(days=7)
    return start, start + timedelta(days=6)


def _owner_context(business: Business) -> BusinessContext:
    membership = SimpleNamespace(role=BusinessRole.OWNER.value, user_id=None)
    return BusinessContext(business=business, membership=membership)  # type: ignore[arg-type]


def filter_for_role(report_data: dict[str, Any], role: str) -> dict[str, Any]:
    """Remove cost and margin figures for roles that may not see them (staff)."""
    if role in (BusinessRole.OWNER.value, BusinessRole.MANAGER.value):
        return report_data
    filtered = dict(report_data)
    report = dict(filtered.get("report") or {})
    report["products"] = [
        {**product, **dict.fromkeys(COST_FIELDS), "cost_data_complete": False}
        for product in report.get("products") or []
    ]
    filtered["report"] = report
    return filtered


async def compute_weekly_snapshot(
    session: AsyncSession,
    business: Business,
    *,
    period_start: date,
) -> dict[str, Any]:
    from app.modules.agents.llm import (
        build_chat_model,
        explain_in_urdu,
        restock_figures,
        sales_report_figures,
    )
    from app.modules.analytics.restock import _get_suggestions
    from app.modules.analytics.sales_reports import get_sales_report

    context = _owner_context(business)
    report = await get_sales_report(
        period_type="weekly",
        period_date=period_start,
        week_start=business.report_week_start or "monday",
        context=context,
        session=session,
    )
    suggestions = await _get_suggestions(context=context, session=session)
    report_json = report.model_dump(mode="json")
    restock_json = {
        "count": len(suggestions),
        "items": [item.model_dump(mode="json") for item in suggestions],
    }
    model = build_chat_model() if get_settings().agent_explanations_enabled else None
    sales_text, _ = await explain_in_urdu("sales_report", sales_report_figures(report_json), model)
    restock_text, _ = await explain_in_urdu("restock", restock_figures(restock_json), model)
    return {
        "report": report_json,
        "restock": restock_json,
        "explanation_ur": f"{sales_text} {restock_text}".strip(),
    }


async def prepare_weekly_report(
    session: AsyncSession,
    business: Business,
    *,
    today: date | None = None,
) -> ReportRun:
    """Create (or return the existing) snapshot for the business's last closed week."""
    timezone = business_timezone(business)
    local_today = today or datetime.now(timezone).date()
    week_start = business.report_week_start or "monday"
    start, end = last_closed_week(local_today, week_start)
    existing = await session.execute(
        select(ReportRun).where(
            ReportRun.business_id == business.id,
            ReportRun.period_type == "weekly",
            ReportRun.period_start == start,
            ReportRun.week_start == week_start,
        )
    )
    run = existing.scalar_one_or_none()
    if run is not None:
        return run
    data = await compute_weekly_snapshot(session, business, period_start=start)
    run = ReportRun(
        business_id=business.id,
        period_type="weekly",
        period_start=start,
        period_end=end,
        week_start=week_start,
        timezone=str(timezone),
        report_data=data,
    )
    session.add(run)
    try:
        await session.commit()
    except IntegrityError:
        # Another worker saved the same week first; use that snapshot.
        await session.rollback()
        again = await session.execute(
            select(ReportRun).where(
                ReportRun.business_id == business.id,
                ReportRun.period_start == start,
                ReportRun.week_start == week_start,
            )
        )
        return again.scalar_one()
    await session.refresh(run)
    return run


async def run_weekly_reports(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    today: date | None = None,
) -> int:
    """Prepare snapshots for every active business. Returns how many were processed."""
    async with session_factory() as session:
        result = await session.execute(select(Business.id).where(Business.is_active.is_(True)))
        business_ids = list(result.scalars().all())
    processed = 0
    for business_id in business_ids:
        async with session_factory() as session:
            business = await session.get(Business, business_id)
            if business is None:
                continue
            try:
                await prepare_weekly_report(session, business, today=today)
                processed += 1
            except Exception:  # noqa: BLE001 - one business must not stop the others
                await session.rollback()
                logger.exception(
                    "Weekly report failed",
                    extra={"extra_fields": {"business_id": str(business_id)}},
                )
    return processed


async def scheduler_loop(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    interval_minutes: int,
) -> None:
    """Background loop; running it often is safe because each week is saved once."""
    while True:
        try:
            count = await run_weekly_reports(session_factory)
            logger.info(
                "Weekly report scheduler run complete",
                extra={"extra_fields": {"businesses": count, "at": datetime.now(UTC).isoformat()}},
            )
        except Exception:  # noqa: BLE001
            logger.exception("Weekly report scheduler run failed")
        await asyncio.sleep(max(1, interval_minutes) * 60)
