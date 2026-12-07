"""Integration tests for Milestone 7 voice/text command orchestration flows."""

from decimal import Decimal

import pytest
from httpx import AsyncClient


async def _setup_business_with_catalog(client: AsyncClient) -> tuple[dict[str, str], str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Cmd Vendor",
            "email": "cmd@example.com",
            "password": "Password123!",
        },
    )
    token = reg.json()["access_token"]
    biz = await client.post(
        "/api/v1/businesses",
        json={"name": "Lahore Mart", "business_type": "retail"},
        headers={"Authorization": f"Bearer {token}"},
    )
    biz_id = biz.json()["business"]["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Business-Id": biz_id}

    # Sugar with Urdu & Roman Urdu aliases
    await client.post(
        "/api/v1/products",
        json={
            "name": "Sugar",
            "unit_code": "kg",
            "initial_stock": "10",
            "low_stock_threshold": "5",
            "aliases": ["چینی", "Cheeni"],
        },
        headers=headers,
    )
    # Two oil products to trigger ambiguity on "oil"
    await client.post(
        "/api/v1/products",
        json={"name": "Cooking Oil", "unit_code": "litre", "initial_stock": "8"},
        headers=headers,
    )
    await client.post(
        "/api/v1/products",
        json={"name": "Mustard Oil", "unit_code": "litre", "initial_stock": "4"},
        headers=headers,
    )
    return headers, biz_id


@pytest.mark.integration
async def test_voice_and_text_commands_execute_stock_changes(client: AsyncClient) -> None:
    headers, _ = await _setup_business_with_catalog(client)

    # 1. Urdu voice upload via mock STT
    urdu_bytes = "MOCK_TRANSCRIPT:چینی میں پانچ کلو شامل کر دو۔".encode()
    voice_resp = await client.post(
        "/api/v1/voice/commands",
        files={"audio": ("urdu.webm", urdu_bytes, "audio/webm")},
        headers=headers,
    )
    assert voice_resp.status_code == 200
    v_data = voice_resp.json()
    assert v_data["status"] == "executed"
    assert v_data["intent"] == "add_stock"
    assert Decimal(v_data["parsed_payload"]["execution_result"]["new_stock"]) == Decimal("15.000")

    # 2. Roman Urdu text command
    roman_resp = await client.post(
        "/api/v1/commands/text",
        json={"text": "Cheeni mein 2 kilo add kar do."},
        headers=headers,
    )
    assert roman_resp.status_code == 200
    assert roman_resp.json()["status"] == "executed"
    assert (
        Decimal(roman_resp.json()["parsed_payload"]["execution_result"]["new_stock"])
        == Decimal("17.000")
    )


@pytest.mark.integration
async def test_unknown_product_requires_confirmation_and_supports_decline(
    client: AsyncClient,
) -> None:
    headers, _ = await _setup_business_with_catalog(client)

    # Unknown product: "Add 5 packets of tea" -> awaiting_confirmation
    cmd_resp = await client.post(
        "/api/v1/commands/text",
        json={"text": "Add 5 packets of tea"},
        headers=headers,
    )
    assert cmd_resp.status_code == 200
    cmd = cmd_resp.json()
    assert cmd["status"] == "awaiting_confirmation"
    assert "does not exist in your product list" in cmd["clarification_message"]

    # Confirming creates Tea + opening_balance stock=5 in one transaction
    confirm_resp = await client.post(
        f"/api/v1/commands/{cmd['id']}/confirm",
        json={"confirmed": True},
        headers=headers,
    )
    assert confirm_resp.status_code == 200
    confirmed = confirm_resp.json()
    assert confirmed["status"] == "executed"
    assert Decimal(confirmed["parsed_payload"]["execution_result"]["current_stock"]) == Decimal(
        "5.000"
    )

    # Confirming the SAME executed command again is rejected (executed at most once)
    reconfirm = await client.post(
        f"/api/v1/commands/{cmd['id']}/confirm",
        json={"confirmed": True},
        headers=headers,
    )
    assert reconfirm.status_code == 409

    # Decline path: "Add 3 boxes of soap" -> decline -> cancelled, soap NOT created
    cmd2_resp = await client.post(
        "/api/v1/commands/text",
        json={"text": "Add 3 boxes of soap"},
        headers=headers,
    )
    cmd2_id = cmd2_resp.json()["id"]
    assert cmd2_resp.json()["status"] == "awaiting_confirmation"

    decline_resp = await client.post(
        f"/api/v1/commands/{cmd2_id}/confirm",
        json={"confirmed": False},
        headers=headers,
    )
    assert decline_resp.status_code == 200
    assert decline_resp.json()["status"] == "cancelled"

    # Cancelled command cannot be confirmed afterwards
    after_cancel = await client.post(
        f"/api/v1/commands/{cmd2_id}/confirm",
        json={"confirmed": True},
        headers=headers,
    )
    assert after_cancel.status_code == 409


@pytest.mark.integration
async def test_ambiguous_product_requires_clarification_and_executes_on_reply(
    client: AsyncClient,
) -> None:
    headers, _ = await _setup_business_with_catalog(client)

    ambig_resp = await client.post(
        "/api/v1/commands/text",
        json={"text": "Add 5 litre of oil"},
        headers=headers,
    )
    assert ambig_resp.status_code == 200
    cmd = ambig_resp.json()
    assert cmd["status"] == "needs_clarification"
    assert "Cooking Oil" in cmd["clarification_message"]
    assert "Mustard Oil" in cmd["clarification_message"]

    clarify_resp = await client.post(
        f"/api/v1/commands/{cmd['id']}/clarify",
        json={"answer": "I mean Cooking Oil"},
        headers=headers,
    )
    assert clarify_resp.status_code == 200
    clarified = clarify_resp.json()
    assert clarified["status"] == "executed"
    assert clarified["parsed_payload"]["execution_result"]["product_name"] == "Cooking Oil"
    assert Decimal(clarified["parsed_payload"]["execution_result"]["new_stock"]) == Decimal(
        "13.000"
    )

    # Check GET /commands/{id} and GET /commands/history
    get_resp = await client.get(f"/api/v1/commands/{cmd['id']}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["status"] == "executed"

    hist_resp = await client.get("/api/v1/commands/history", headers=headers)
    assert hist_resp.status_code == 200
    assert hist_resp.json()["total"] == 1
