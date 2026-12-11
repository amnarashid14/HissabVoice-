"""Shared helpers for integration tests that follow the preview -> review -> Save flow."""

from typing import Any

from httpx import AsyncClient


async def register_business(
    client: AsyncClient,
    *,
    email: str,
    biz_name: str,
    business_type: str = "general_trade",
) -> tuple[dict[str, str], str, str]:
    """Register a user, create a business, and return (headers, business_id, user_id)."""
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Vendor User", "email": email, "password": "Password123!"},
    )
    assert reg.status_code in (200, 201), reg.text
    token = reg.json()["access_token"]
    user_id = reg.json()["user"]["id"]
    biz = await client.post(
        "/api/v1/businesses",
        json={"name": biz_name, "business_type": business_type},
        headers={"Authorization": f"Bearer {token}"},
    )
    biz_id = biz.json()["business"]["id"]
    return {"Authorization": f"Bearer {token}", "X-Business-Id": biz_id}, biz_id, user_id


async def save_command(
    client: AsyncClient,
    headers: dict[str, str],
    command_id: str,
    idempotency_key: str,
) -> dict[str, Any]:
    saved = await client.post(
        f"/api/v1/commands/{command_id}/save",
        headers={**headers, "Idempotency-Key": idempotency_key},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["status"] == "executed"
    return saved.json()


async def create_product(
    client: AsyncClient,
    headers: dict[str, str],
    product: dict[str, Any],
    idempotency_key: str,
) -> dict[str, Any]:
    """Manual product form: preview -> confirm -> Save. Returns the product resource."""
    body = {"name_ur": product["name"], "name_en": product["name"], "selling_price": "100"}
    body.update(product)
    if body.get("initial_stock") not in (None, "0") and "purchase_price" not in body:
        body["purchase_price"] = "50"
    resp = await client.post("/api/v1/products", json=body, headers=headers)
    assert resp.status_code == 202, resp.text
    command_id = resp.json()["id"]
    confirm = await client.post(
        f"/api/v1/commands/{command_id}/confirm", json={"confirmed": True}, headers=headers
    )
    assert confirm.status_code == 200, confirm.text
    saved = await save_command(client, headers, command_id, idempotency_key)
    product_id = saved["parsed_payload"]["execution_result"]["product_id"]
    fetched = await client.get(f"/api/v1/products/{product_id}", headers=headers)
    assert fetched.status_code == 200, fetched.text
    return fetched.json()


async def adjust_stock(
    client: AsyncClient,
    headers: dict[str, str],
    payload: dict[str, Any],
    idempotency_key: str,
) -> dict[str, Any]:
    """Manual stock form: preview, then Save. Returns the execution result."""
    preview = await client.post("/api/v1/inventory/adjustments", json=payload, headers=headers)
    assert preview.status_code == 200, preview.text
    assert preview.json()["status"] == "awaiting_review"
    # Manual forms go through the same orchestrator -> Inventory Specialist path as voice.
    assert preview.json()["parsed_payload"]["agent"]["tool"] == "prepare_stock_change"
    saved = await save_command(client, headers, preview.json()["id"], idempotency_key)
    return saved["parsed_payload"]["execution_result"]
