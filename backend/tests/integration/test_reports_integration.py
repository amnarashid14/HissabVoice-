"""Integration tests for weekly snapshots, CSV/PDF export, and inventory return."""

import csv
import io
from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.analytics.weekly import last_closed_week, run_weekly_reports
from tests.integration.helpers import create_product, register_business, save_command


async def _business_with_sale(client: AsyncClient) -> dict[str, str]:
    headers, _biz, _user = await register_business(
        client, email="reports@example.com", biz_name="Report Mart"
    )
    await create_product(
        client,
        headers,
        {
            "name": "Sugar",
            "name_ur": "چینی",
            "unit_code": "kg",
            "initial_stock": "20",
            "purchase_price": "100",
            "selling_price": "150",
        },
        "seed-report-0001",
    )
    sale = await client.post(
        "/api/v1/commands/text", json={"text": "Sold 4 kg Sugar"}, headers=headers
    )
    assert sale.json()["status"] == "awaiting_review", sale.text
    await save_command(client, headers, sale.json()["id"], "save-report-sale1")
    return headers


@pytest.mark.unit
def test_last_closed_week_supports_monday_and_saturday_weeks() -> None:
    wednesday = date(2026, 12, 9)
    assert last_closed_week(wednesday, "monday") == (date(2026, 11, 30), date(2026, 12, 6))
    assert last_closed_week(wednesday, "saturday") == (date(2026, 11, 28), date(2026, 12, 4))


@pytest.mark.integration
async def test_weekly_snapshot_is_saved_once_and_listed(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await _business_with_sale(client)

    first = await client.get("/api/v1/reports/weekly/latest", headers=headers)
    assert first.status_code == 200, first.text
    snapshot = first.json()
    assert snapshot["week_start"] == "monday"
    assert snapshot["explanation_ur"]
    assert "products" in snapshot["report"]

    # The scheduler run is idempotent: the same closed week is stored once.
    factory = async_sessionmaker(bind=db_session.bind, expire_on_commit=False)
    assert await run_weekly_reports(factory) == 1
    listed = await client.get("/api/v1/reports/weekly", headers=headers)
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == snapshot["id"]


@pytest.mark.integration
async def test_csv_and_urdu_pdf_export_and_inventory_return(client: AsyncClient) -> None:
    headers = await _business_with_sale(client)

    report = await client.get(
        "/api/v1/reports", params={"period_type": "daily"}, headers=headers
    )
    assert report.status_code == 200
    sugar = report.json()["products"][0]
    assert sugar["units_sold"] == "4.000"
    assert sugar["gross_profit"] == "200.00"
    # Stocked moments ago: under a day of stock history is too short for GMROI
    # (the time-weighted average itself is covered in test_average_stock_unit.py).
    assert sugar["inventory_return"] is None

    csv_resp = await client.get(
        "/api/v1/reports/export",
        params={"format": "csv", "period_type": "daily"},
        headers=headers,
    )
    assert csv_resp.status_code == 200
    assert csv_resp.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
    header = next(row for row in rows if row and row[0] == "product_name_ur")
    assert "gross_profit" in header
    assert any(row and row[0] == "چینی" for row in rows)

    pdf_resp = await client.get(
        "/api/v1/reports/export",
        params={"format": "pdf", "period_type": "weekly",
                "period_date": str(date.today() - timedelta(days=0))},
        headers=headers,
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")
