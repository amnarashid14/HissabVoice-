"""Integration tests for Milestone 4 inventory operations, locking, and idempotency."""

import asyncio
import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.modules.inventory.service import InventoryService
from tests.conftest import get_test_database_url


async def _setup_vendor_with_products(client: AsyncClient) -> tuple[dict[str, str], str, str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Inventory Vendor",
            "email": "inv@example.com",
            "password": "Password123!",
        },
    )
    token = reg.json()["access_token"]
    user_id = reg.json()["user"]["id"]

    biz = await client.post(
        "/api/v1/businesses",
        json={"name": "Metro Traders", "business_type": "wholesale"},
        headers={"Authorization": f"Bearer {token}"},
    )
    biz_id = biz.json()["business"]["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Business-Id": biz_id}

    sugar_resp = await client.post(
        "/api/v1/products",
        json={
            "name": "Sugar",
            "unit_code": "kg",
            "initial_stock": "10.500",
            "low_stock_threshold": "5.000",
        },
        headers=headers,
    )
    assert sugar_resp.status_code == 201
    sugar_id = sugar_resp.json()["id"]

    soap_resp = await client.post(
        "/api/v1/products",
        json={
            "name": "Bath Soap",
            "unit_code": "piece",
            "initial_stock": "3",
            "low_stock_threshold": "5",
        },
        headers=headers,
    )
    assert soap_resp.status_code == 201
    soap_id = soap_resp.json()["id"]

    return headers, biz_id, user_id, sugar_id + "|" + soap_id


@pytest.mark.integration
async def test_stock_in_out_set_opening_balance_and_guards(client: AsyncClient) -> None:
    headers, _biz_id, _user_id, ids = await _setup_vendor_with_products(client)
    sugar_id, soap_id = ids.split("|")

    # 1. Opening balance movement recorded atomically on creation
    movs = await client.get(
        "/api/v1/inventory/movements",
        params={"product_id": sugar_id},
        headers=headers,
    )
    assert movs.status_code == 200
    assert movs.json()["total"] == 1
    assert movs.json()["items"][0]["movement_type"] == "opening_balance"
    assert Decimal(movs.json()["items"][0]["new_stock"]) == Decimal("10.500")

    # 2. Add stock (Decimal precision)
    add_resp = await client.post(
        "/api/v1/inventory/adjustments",
        json={
            "product_id": sugar_id,
            "operation": "add_stock",
            "quantity": "4.250",
            "unit_code": "kg",
            "reason": "restock",
        },
        headers={**headers, "Idempotency-Key": "key-add-1"},
    )
    assert add_resp.status_code == 200
    assert Decimal(add_resp.json()["new_stock"]) == Decimal("14.750")

    # 3. Idempotency replay with same key & payload returns original result, no duplicate movement
    replay_resp = await client.post(
        "/api/v1/inventory/adjustments",
        json={
            "product_id": sugar_id,
            "operation": "add_stock",
            "quantity": "4.250",
            "unit_code": "kg",
            "reason": "restock",
        },
        headers={**headers, "Idempotency-Key": "key-add-1"},
    )
    assert replay_resp.status_code == 200
    assert replay_resp.json() == add_resp.json()

    # 4. Same Idempotency-Key with DIFFERENT payload returns 409
    mismatch_resp = await client.post(
        "/api/v1/inventory/adjustments",
        json={
            "product_id": sugar_id,
            "operation": "add_stock",
            "quantity": "9.000",
            "unit_code": "kg",
        },
        headers={**headers, "Idempotency-Key": "key-add-1"},
    )
    assert mismatch_resp.status_code == 409
    assert mismatch_resp.json()["error"]["code"] == "IDEMPOTENCY_PAYLOAD_MISMATCH"

    # 5. Remove stock beyond available fails with 400 INSUFFICIENT_STOCK
    over_remove = await client.post(
        "/api/v1/inventory/adjustments",
        json={
            "product_id": sugar_id,
            "operation": "remove_stock",
            "quantity": "50",
            "unit_code": "kg",
        },
        headers={**headers, "Idempotency-Key": "key-rem-fail"},
    )
    assert over_remove.status_code == 400
    assert over_remove.json()["error"]["code"] == "INSUFFICIENT_STOCK"

    # 6. Unit mismatch fails with 422
    unit_err = await client.post(
        "/api/v1/inventory/adjustments",
        json={
            "product_id": sugar_id,
            "operation": "add_stock",
            "quantity": "2",
            "unit_code": "packet",
        },
        headers={**headers, "Idempotency-Key": "key-unit-fail"},
    )
    assert unit_err.status_code == 422
    assert unit_err.json()["error"]["code"] == "UNIT_MISMATCH"

    # 7. Valid remove stock
    rem_resp = await client.post(
        "/api/v1/inventory/adjustments",
        json={
            "product_id": sugar_id,
            "operation": "remove_stock",
            "quantity": "10.000",
            "unit_code": "kg",
        },
        headers={**headers, "Idempotency-Key": "key-rem-1"},
    )
    assert rem_resp.status_code == 200
    assert Decimal(rem_resp.json()["new_stock"]) == Decimal("4.750")

    # 8. Low-stock now includes BOTH sugar (4.750 <= 5.000) and soap (3 <= 5)
    low_resp = await client.get("/api/v1/inventory/low-stock", headers=headers)
    assert low_resp.status_code == 200
    assert len(low_resp.json()) == 2

    # 9. Summary separates kg and piece buckets
    sum_resp = await client.get("/api/v1/inventory/summary", headers=headers)
    assert sum_resp.status_code == 200
    summary = sum_resp.json()
    assert summary["low_stock_count"] == 2
    buckets = {b["unit_code"]: Decimal(b["total_stock"]) for b in summary["totals_by_unit"]}
    assert buckets == {"kg": Decimal("4.750"), "piece": Decimal("3.000")}

    # 10. Set stock to same value is no-op (no new movement), set to 20 creates stock_set
    noop_resp = await client.post(
        "/api/v1/inventory/adjustments",
        json={
            "product_id": sugar_id,
            "operation": "set_stock",
            "quantity": "4.750",
            "unit_code": "kg",
        },
        headers={**headers, "Idempotency-Key": "key-set-noop"},
    )
    assert noop_resp.status_code == 200
    assert noop_resp.json()["no_op"] is True

    set_resp = await client.post(
        "/api/v1/inventory/adjustments",
        json={
            "product_id": sugar_id,
            "operation": "set_stock",
            "quantity": "20",
            "unit_code": "kg",
        },
        headers={**headers, "Idempotency-Key": "key-set-1"},
    )
    assert set_resp.status_code == 200
    assert Decimal(set_resp.json()["quantity_change"]) == Decimal("15.250")
    assert Decimal(set_resp.json()["new_stock"]) == Decimal("20.000")

    # 11. Inactive product rejects stock changes
    await client.delete(f"/api/v1/products/{soap_id}", headers=headers)
    inactive_adj = await client.post(
        "/api/v1/inventory/adjustments",
        json={
            "product_id": soap_id,
            "operation": "add_stock",
            "quantity": "5",
            "unit_code": "piece",
        },
        headers={**headers, "Idempotency-Key": "key-inactive"},
    )
    assert inactive_adj.status_code == 400
    assert inactive_adj.json()["error"]["code"] == "PRODUCT_INACTIVE"


@pytest.mark.integration
async def test_concurrent_stock_updates_preserve_exact_balance(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers, biz_id, user_id, ids = await _setup_vendor_with_products(client)
    sugar_id, _soap_id = ids.split("|")
    biz_uuid = uuid.UUID(biz_id)
    user_uuid = uuid.UUID(user_id)
    prod_uuid = uuid.UUID(sugar_id)

    engine = create_async_engine(get_test_database_url(), poolclass=NullPool)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async def worker_add(amount: Decimal) -> None:
        async with session_factory() as s:
            svc = InventoryService(s)
            await svc.add_stock(
                business_id=biz_uuid,
                user_id=user_uuid,
                product_id=prod_uuid,
                quantity=amount,
                unit_code="kg",
                reason="concurrent_test",
            )

    # Initial stock is 10.500; run 10 concurrent +2.000 additions => expected 30.500
    await asyncio.gather(*(worker_add(Decimal("2.000")) for _ in range(10)))
    await engine.dispose()

    prod_resp = await client.get(f"/api/v1/products/{sugar_id}", headers=headers)
    assert prod_resp.status_code == 200
    assert Decimal(prod_resp.json()["current_stock"]) == Decimal("30.500")
