"""Integration tests for Milestone 8 analytics and unified audit history."""

from decimal import Decimal

import pytest
from httpx import AsyncClient


@pytest.mark.integration
async def test_analytics_overview_low_stock_movements_and_history(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Analytics Vendor",
            "email": "analytics@example.com",
            "password": "Password123!",
        },
    )
    token = reg.json()["access_token"]
    biz = await client.post(
        "/api/v1/businesses",
        json={"name": "Islamabad Pharmacy", "business_type": "pharmacy"},
        headers={"Authorization": f"Bearer {token}"},
    )
    headers = {"Authorization": f"Bearer {token}", "X-Business-Id": biz.json()["business"]["id"]}

    # Create two products with incompatible units (box vs ml)
    await client.post(
        "/api/v1/products",
        json={
            "name": "Panadol",
            "unit_code": "box",
            "initial_stock": "4",
            "low_stock_threshold": "5",
        },
        headers=headers,
    )
    await client.post(
        "/api/v1/products",
        json={
            "name": "Cough Syrup",
            "unit_code": "ml",
            "initial_stock": "500",
            "low_stock_threshold": "100",
        },
        headers=headers,
    )

    # Execute a voice/text command
    cmd_resp = await client.post(
        "/api/v1/commands/text",
        json={"text": "Add 2 box Panadol"},
        headers=headers,
    )
    assert cmd_resp.status_code == 200
    assert cmd_resp.json()["status"] == "executed"

    # Overview keeps units separate & tracks command stats
    overview = await client.get("/api/v1/analytics/overview", headers=headers)
    assert overview.status_code == 200
    ov = overview.json()
    assert ov["inventory"]["active_products"] == 2
    assert ov["inventory"]["low_stock_count"] == 0  # Panadol became 6 > 5
    assert ov["commands"]["executed_commands"] == 1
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
