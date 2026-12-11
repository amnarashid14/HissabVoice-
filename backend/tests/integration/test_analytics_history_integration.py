"""Integration tests for analytics and unified audit history."""

from decimal import Decimal

import pytest
from httpx import AsyncClient

from tests.integration.helpers import create_product, register_business, save_command


@pytest.mark.integration
async def test_analytics_overview_low_stock_movements_and_history(client: AsyncClient) -> None:
    headers, _biz_id, _user_id = await register_business(
        client,
        email="analytics@example.com",
        biz_name="Islamabad Pharmacy",
        business_type="pharmacy",
    )

    # Create two products with incompatible units (box vs ml)
    await create_product(
        client,
        headers,
        {"name": "Panadol", "unit_code": "box", "initial_stock": "4", "low_stock_threshold": "5"},
        "seed-panadol-01",
    )
    await create_product(
        client,
        headers,
        {
            "name": "Cough Syrup",
            "unit_code": "ml",
            "initial_stock": "500",
            "low_stock_threshold": "100",
        },
        "seed-syrup-0001",
    )

    # A text command is previewed by the Inventory Specialist, edited, then saved
    cmd_resp = await client.post(
        "/api/v1/commands/text",
        json={"text": "Add 2 box Panadol"},
        headers=headers,
    )
    assert cmd_resp.status_code == 200
    command_id = cmd_resp.json()["id"]
    review = await client.put(
        f"/api/v1/commands/{command_id}/review",
        json={
            "parsed": {
                "intent": "add_stock",
                "product_name": "Panadol",
                "quantity": "2",
                "unit": "box",
                "unit_cost": "50",
            }
        },
        headers=headers,
    )
    assert review.json()["status"] == "awaiting_review"
    await save_command(client, headers, command_id, "save-panadol-01")

    # Overview keeps units separate & tracks command stats
    overview = await client.get("/api/v1/analytics/overview", headers=headers)
    assert overview.status_code == 200
    ov = overview.json()
    assert ov["inventory"]["active_products"] == 2
    assert ov["inventory"]["low_stock_count"] == 0  # Panadol became 6 > 5
    # Two product forms + one voice/text command were saved
    assert ov["commands"]["executed_commands"] == 3
    assert ov["movements_last_30_days"] == 3  # 2 opening_balance + 1 stock_in

    # Movement analytics groups strictly by (movement_type, unit_code)
    mov_report = await client.get("/api/v1/analytics/movements", headers=headers)
    assert mov_report.status_code == 200
    buckets = {
        (b["movement_type"], b["unit_code"]): Decimal(b["net_quantity_change"])
        for b in mov_report.json()["buckets"]
    }
    assert buckets[("opening_balance", "box")] == Decimal("4.000")
    assert buckets[("opening_balance", "ml")] == Decimal("500.000")
    assert buckets[("stock_in", "box")] == Decimal("2.000")

    # Low-stock analytics endpoint
    low_resp = await client.get("/api/v1/analytics/low-stock", headers=headers)
    assert low_resp.status_code == 200
    assert low_resp.json() == []

    # Unified audit history timeline
    timeline = await client.get("/api/v1/history/timeline", headers=headers)
    assert timeline.status_code == 200
    event_types = {e["event_type"] for e in timeline.json()}
    assert event_types == {"stock_movement", "voice_command"}
