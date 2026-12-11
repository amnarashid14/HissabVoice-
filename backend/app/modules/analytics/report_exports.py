"""Weekly report snapshots and CSV / Urdu PDF report export."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_business_context
from app.database.connection import get_db_session
from app.modules.analytics.report_models import ReportRun
from app.modules.analytics.weekly import filter_for_role, prepare_weekly_report
from app.modules.business.service import BusinessContext
from app.shared.enums import BusinessRole
from app.shared.schemas import PaginatedResponse

router = APIRouter(prefix="/reports", tags=["reports"])

FONT_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
PERFORMANCE_UR = {"fast": "تیز", "slow": "سست", "insufficient_data": "ناکافی ڈیٹا"}
PERIOD_UR = {"daily": "روزانہ", "weekly": "ہفتہ وار", "monthly": "ماہانہ"}


class WeeklyReportResponse(BaseModel):
    id: uuid.UUID
    period_start: date
    period_end: date
    week_start: str
    timezone: str
    prepared_at: datetime
    report: dict[str, Any]
    restock: dict[str, Any]
    explanation_ur: str | None = None


def _to_response(run: ReportRun, role: str) -> WeeklyReportResponse:
    data = filter_for_role(run.report_data, role)
    return WeeklyReportResponse(
        id=run.id,
        period_start=run.period_start,
        period_end=run.period_end,
        week_start=run.week_start,
        timezone=run.timezone,
        prepared_at=run.created_at,
        report=data.get("report") or {},
        restock=data.get("restock") or {},
        explanation_ur=data.get("explanation_ur"),
    )


@router.get(
    "/weekly/latest",
    response_model=WeeklyReportResponse,
    summary="Latest closed-week report (prepared by the scheduler, or now if missing)",
)
async def latest_weekly_report(
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> WeeklyReportResponse:
    run = await prepare_weekly_report(session, context.business)
    return _to_response(run, context.membership.role)


@router.get(
    "/weekly",
    response_model=PaginatedResponse[WeeklyReportResponse],
    summary="List saved weekly report snapshots, newest first",
)
async def list_weekly_reports(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=52),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedResponse[WeeklyReportResponse]:
    base = select(ReportRun).where(ReportRun.business_id == context.business.id)
    total = (
        await session.execute(select(func.count()).select_from(base.subquery()))
    ).scalar_one()
    rows = await session.execute(
        base.order_by(ReportRun.period_start.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return PaginatedResponse[WeeklyReportResponse](
        items=[_to_response(run, context.membership.role) for run in rows.scalars().all()],
        total=total,
        page=page,
        page_size=page_size,
    )


def _can_view_cost(role: str) -> bool:
    return role in (BusinessRole.OWNER.value, BusinessRole.MANAGER.value)


def _fmt(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, Decimal):
        return f"{value.normalize():f}"
    return str(value)


def report_csv(report: dict[str, Any], role: str) -> bytes:
    show_cost = _can_view_cost(role)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["period", report["period_type"], report["period_start"], report["period_end"]])
    writer.writerow(["timezone", report["timezone"], "currency", report["currency"]])
    writer.writerow(["total_revenue", report["total_revenue"]])
    writer.writerow([])
    header = [
        "product_name_ur",
        "product_name_en",
        "unit",
        "units_sold",
        "revenue",
        "previous_units_sold",
        "previous_revenue",
        "current_stock",
        "days_to_sell_current_stock_estimate",
        "performance",
    ]
    if show_cost:
        header += ["gross_profit", "inventory_return"]
    writer.writerow(header)
    for product in report["products"]:
        row = [
            product["name_ur"],
            product["name_en"],
            product["unit_code"],
            product["units_sold"],
            product["revenue"],
            product["previous_units_sold"],
            product["previous_revenue"],
            product["current_stock"],
            _fmt(product.get("days_to_sell_current_stock")),
            product["performance_label"],
        ]
        if show_cost:
            row += [_fmt(product.get("gross_profit")), _fmt(product.get("inventory_return"))]
        writer.writerow(row)
    # UTF-8 BOM so Excel shows Urdu correctly.
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def report_pdf(
    report: dict[str, Any],
    role: str,
    business_name: str,
    explanation_ur: str | None,
) -> bytes:
    from fpdf import FPDF
    from fpdf.enums import XPos, YPos
    from fpdf.fonts import FontFace

    show_cost = _can_view_cost(role)
    pdf = FPDF(orientation="L" if show_cost else "P")
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()
    pdf.add_font("nastaliq", fname=str(FONT_DIR / "NotoNastaliqUrdu-Regular.ttf"))
    pdf.add_font("sans", fname=str(FONT_DIR / "NotoSans-Regular.ttf"))
    pdf.set_fallback_fonts(["sans"])
    pdf.set_text_shaping(use_shaping_engine=True, direction="rtl", script="arab", language="urd")

    def line(text: str, size: int) -> None:
        pdf.set_font("nastaliq", size=size)
        pdf.multi_cell(0, size + 2, text, align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    period = PERIOD_UR.get(report["period_type"], "")
    line(f"{business_name}: {period} فروخت کی رپورٹ", 16)
    line(
        f"مدت: {report['period_start']} تا {report['period_end']} ({report['timezone']})", 11
    )
    line(f"کل آمدنی: {report['total_revenue']} {report['currency']}", 12)
    if explanation_ur:
        line(explanation_ur, 11)
    pdf.ln(2)

    headings = [
        "پروڈکٹ",
        "فروخت شدہ",
        "آمدنی",
        "پچھلی مدت",
        "موجودہ اسٹاک",
        "فروخت میں دن (اندازہ)",
        "کارکردگی",
    ]
    if show_cost:
        headings += ["مجموعی منافع", "انوینٹری ریٹرن"]
    rows = []
    for product in report["products"]:
        row = [
            f"{product['name_ur']} / {product['name_en']}",
            f"{product['units_sold']} {product['unit_code']}",
            str(product["revenue"]),
            str(product["previous_units_sold"]),
            str(product["current_stock"]),
            _fmt(product.get("days_to_sell_current_stock")),
            PERFORMANCE_UR.get(product["performance_label"], product["performance_label"]),
        ]
        if show_cost:
            row += [_fmt(product.get("gross_profit")), _fmt(product.get("inventory_return"))]
        rows.append(row)

    pdf.set_font("nastaliq", size=9)
    with pdf.table(
        text_align="RIGHT",
        line_height=10,
        headings_style=FontFace(emphasis="", fill_color=(226, 239, 232)),
    ) as table:
        # Right-to-left: first logical column is drawn on the right.
        for values in [headings, *rows]:
            cells = table.row()
            for value in reversed(values):
                cells.cell(value)
    pdf.ln(3)
    line(
        "نوٹ: صرف درج شدہ فروخت شامل ہے؛ گھریلو استعمال، خراب یا ضائع شدہ مال فروخت میں شمار نہیں۔"
        " فروخت میں دن صرف اندازہ ہے۔",
        9,
    )
    return bytes(pdf.output())


@router.get(
    "/export",
    response_class=Response,
    summary="Download a sales report as CSV or Urdu PDF",
)
async def export_report(
    format: Literal["csv", "pdf"] = Query(default="pdf"),
    period_type: str = Query(default="weekly", pattern="^(daily|weekly|monthly)$"),
    period_date: date | None = None,
    week_start: str | None = Query(default=None, pattern="^(monday|saturday)$"),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    from app.modules.agents.llm import build_chat_model, explain_in_urdu, sales_report_figures
    from app.modules.analytics.sales_reports import get_sales_report

    report_model = await get_sales_report(
        period_type=period_type,
        period_date=period_date,
        week_start=week_start or context.business.report_week_start or "monday",
        context=context,
        session=session,
    )
    report = report_model.model_dump(mode="json")
    role = context.membership.role
    filename = f"hissab-report-{report['period_type']}-{report['period_start']}"
    if format == "csv":
        return Response(
            content=report_csv(report, role),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'},
        )
    explanation, _ = await explain_in_urdu(
        "sales_report", sales_report_figures(report), build_chat_model()
    )
    return Response(
        content=report_pdf(report, role, context.business.name, explanation),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}.pdf"'},
    )
