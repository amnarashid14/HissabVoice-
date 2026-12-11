"""Owner-only sale correction: voice/text flow with sale choice, and the manual form."""

from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.modules.commands.service import _parse_choice_number, _parse_sale_classification
from tests.integration.helpers import create_product, register_business, save_command


async def _record_sale(
    client: AsyncClient, headers: dict[str, str], product_id: str, qty: str, key: str
) -> None:
    preview = await client.post(
        "/api/v1/sales/preview",
        json={"product_id": product_id, "quantity": qty, "unit_code": "kg"},
        headers=headers,
    )
    assert preview.status_code == 201, preview.text
    assert preview.json()["status"] == "awaiting_review", preview.text
    await save_command(client, headers, preview.json()["id"], key)


async def _stock(client: AsyncClient, headers: dict[str, str], product_id: str) -> Decimal:
    resp = await client.get(f"/api/v1/products/{product_id}", headers=headers)
    return Decimal(resp.json()["current_stock"])


@pytest.mark.asyncio
async def test_text_sale_correction_asks_which_sale_then_restores_stock(
    client: AsyncClient,
) -> None:
    headers, _, _ = await register_business(client, email="fix@example.com", biz_name="Fix Store")
    rice = await create_product(
        client, headers, {"name": "Rice", "unit_code": "kg", "initial_stock": "20"}, "seed-rice-1"
    )
    await _record_sale(client, headers, rice["id"], "3", "sale-rice-0001")
    await _record_sale(client, headers, rice["id"], "5", "sale-rice-0002")
    assert await _stock(client, headers, rice["id"]) == Decimal("12")

    resp = await client.post(
        "/api/v1/commands/text", json={"text": "wrong sale rice 2 kg"}, headers=headers
    )
    assert resp.status_code in (200, 201), resp.text
    body = resp.json()
    assert body["status"] == "needs_clarification", body
    assert len(body["parsed_payload"]["sale_candidates"]) == 2
    assert body["parsed_payload"]["agent"]["tool"] == "prepare_sale_correction"

    clarified = await client.post(
        f"/api/v1/commands/{body['id']}/clarify", json={"answer": "2"}, headers=headers
    )
    assert clarified.status_code == 200, clarified.text
    review = clarified.json()
    assert review["status"] == "awaiting_review", review
    assert review["parsed_payload"]["review"]["action"] == "sale_correction"
    chosen = body["parsed_payload"]["sale_candidates"][1]
    assert review["parsed_payload"]["review"]["sale_id"] == chosen["id"]
    # Nothing changes before Save.
    assert await _stock(client, headers, rice["id"]) == Decimal("12")

    await save_command(client, headers, body["id"], "fix-rice-save-1")
    assert await _stock(client, headers, rice["id"]) == Decimal("14")


@pytest.mark.asyncio
async def test_manual_sale_void_restores_stock(client: AsyncClient) -> None:
    headers, _, _ = await register_business(client, email="void@example.com", biz_name="Void Co")
    dal = await create_product(
        client, headers, {"name": "Dal", "unit_code": "kg", "initial_stock": "10"}, "seed-dal-01"
    )
    await _record_sale(client, headers, dal["id"], "4", "sale-dal-00001")
    sales = await client.get("/api/v1/sales", headers=headers)
    sale_id = sales.json()["items"][0]["id"]

    bad = await client.post(
        f"/api/v1/sales/{sale_id}/correction", json={"corrected_quantity": "4"}, headers=headers
    )
    assert bad.status_code == 409, bad.text

    preview = await client.post(
        f"/api/v1/sales/{sale_id}/correction",
        json={"corrected_quantity": "0", "reason_note": "entered twice"},
        headers=headers,
    )
    assert preview.status_code == 201, preview.text
    assert preview.json()["parsed_payload"]["review"]["stock_after"] == "10.000"
    await save_command(client, headers, preview.json()["id"], "void-dal-save1")
    assert await _stock(client, headers, dal["id"]) == Decimal("10")


def test_choice_and_classification_parsing() -> None:
    assert _parse_choice_number("2") == 2
    assert _parse_choice_number("۳") == 3
    assert _parse_choice_number("doosri wali") == 2
    assert _parse_choice_number("hmm") is None
    assert _parse_sale_classification("sale") == "sale"
    assert _parse_sale_classification("non-sale") == "non_sale"
    assert _parse_sale_classification("nahi, kharab ho gaya") == "non_sale"
    assert _parse_sale_classification("ہاں فروخت ہوا") == "sale"
    assert _parse_sale_classification("فروخت نہیں") == "non_sale"
    assert _parse_sale_classification("maybe") is None
