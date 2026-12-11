"""Zero-stock archive, 30-day recovery window, and removal from the live catalogue."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.products.models import Product
from tests.integration.helpers import create_product, register_business


@pytest.mark.integration
@pytest.mark.asyncio
async def test_archived_product_leaves_catalogue_after_30_days(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    headers, _, _ = await register_business(
        client, email="life@example.com", biz_name="Lifecycle Store"
    )
    await create_product(
        client, headers, {"name": "Ghee", "unit_code": "kg", "initial_stock": "3"}, "seed-ghee-1"
    )
    tea = await create_product(
        client,
        headers,
        {"name": "Tea", "unit_code": "piece", "initial_stock": "0", "aliases": ["chai"]},
        "seed-tea-01",
    )
    removed = await client.delete(f"/api/v1/products/{tea['id']}", headers=headers)
    assert removed.status_code == 200, removed.text
    body = removed.json()
    assert body["lifecycle_state"] == "archived"
    assert body["recovery_deadline"] is not None

    async def names(status: str) -> list[str]:
        resp = await client.get("/api/v1/products", params={"status": status}, headers=headers)
        assert resp.status_code == 200, resp.text
        return sorted(item["name"] for item in resp.json()["items"])

    assert await names("all") == ["Ghee", "Tea"]
    assert await names("archived") == ["Tea"]
    assert await names("removed") == []

    # Simulate the 30-day window passing.
    await db_session.execute(
        update(Product)
        .where(Product.id == uuid.UUID(tea["id"]))
        .values(archived_at=datetime.now(UTC) - timedelta(days=31))
    )
    await db_session.commit()

    assert await names("all") == ["Ghee"]
    assert await names("archived") == []
    assert await names("removed") == ["Tea"]
    legacy = await client.get(
        "/api/v1/products", params={"include_inactive": "true"}, headers=headers
    )
    assert [item["name"] for item in legacy.json()["items"]] == ["Ghee"]

    # History lookup by id still works and shows the removed state.
    detail = await client.get(f"/api/v1/products/{tea['id']}", headers=headers)
    assert detail.json()["lifecycle_state"] == "removed"

    # A new product may reuse the removed product's alias.
    await create_product(
        client,
        headers,
        {"name": "Green Tea", "unit_code": "piece", "initial_stock": "0", "aliases": ["chai"]},
        "seed-gtea-1",
    )
