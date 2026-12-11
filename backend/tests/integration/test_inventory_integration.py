"""Integration tests for inventory operations, locking, and Save idempotency.

Manual stock edits are previewed first and only change stock when the vendor saves.
"""

import asyncio
import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.modules.inventory.service import InventoryService
from tests.conftest import get_test_database_url
from tests.integration.helpers import adjust_stock, create_product, register_business


async def _setup_vendor_with_products(
    client: AsyncClient,
) -> tuple[dict[str, str], str, str, str, str]:
    headers, biz_id, user_id = await register_business(
        client, email="inv@example.com", biz_name="Metro Traders", business_type="wholesale"
    )
    sugar = await create_product(
        client,
        headers,
        {
            "name": "Sugar",
            "unit_code": "kg",
            "initial_stock": "10.500",
            "low_stock_threshold": "5.000",
        },
        "seed-sugar-0001",
    )
    soap = await create_product(
        client,
        headers,
        {
            "name": "Bath Soap",
            "unit_code": "piece",
            "initial_stock": "3",
            "low_stock_threshold": "5",
        },
        "seed-soap-00001",
    )
    return headers, biz_id, user_id, sugar["id"], soap["id"]


@pytest.mark.integration
async def test_stock_in_out_set_opening_balance_and_guards(client: AsyncClient) -> None:
    headers, _biz_id, _user_id, sugar_id, _soap_id = await _setup_vendor_with_products(client)

    # 1. Opening balance movement recorded atomically on creation
    movs = await client.get(
        "/api/v1/inventory/movements", params={"product_id": sugar_id}, headers=headers
    )
    assert movs.status_code == 200
    assert movs.json()["total"] == 1
    assert movs.json()["items"][0]["movement_type"] == "opening_balance"
    assert Decimal(movs.json()["items"][0]["new_stock"]) == Decimal("10.500")

    # 2. Preview does not change stock; Save does (Decimal precision kept)
    add_payload = {
        "product_id": sugar_id,
        "operation": "add_stock",
        "quantity": "4.250",
        "unit_code": "kg",
        "unit_cost": "100",
    }
    preview = await client.post(
        "/api/v1/inventory/adjustments", json=add_payload, headers=headers
    )
    assert preview.status_code == 200
    assert Decimal(preview.json()["parsed_payload"]["review"]["stock_after"]) == Decimal(
        "14.750"
    )
    product = (await client.get(f"/api/v1/products/{sugar_id}", headers=headers)).json()
    assert Decimal(product["current_stock"]) == Decimal("10.500")

    save_headers = {**headers, "Idempotency-Key": "key-add-0001"}
    saved = await client.post(
        f"/api/v1/commands/{preview.json()['id']}/save", headers=save_headers
    )
    assert saved.status_code == 200, saved.text
    assert Decimal(saved.json()["parsed_payload"]["execution_result"]["new_stock"]) == Decimal(
        "14.750"
    )

    # 3. Replaying Save with the same key returns the same result, no duplicate movement
    replay = await client.post(
        f"/api/v1/commands/{preview.json()['id']}/save", headers=save_headers
    )
    assert replay.status_code == 200
    assert replay.json() == saved.json()

    # 4. Saving the same command with a different key is rejected
    other_key = await client.post(
        f"/api/v1/commands/{preview.json()['id']}/save",
        headers={**headers, "Idempotency-Key": "key-add-0002"},
    )
    assert other_key.status_code == 409
    assert other_key.json()["error"]["code"] == "COMMAND_ALREADY_SAVED"

    # 5. Unit mismatch is rejected at preview
    unit_err = await client.post(
        "/api/v1/inventory/adjustments",
        json={**add_payload, "quantity": "2", "unit_code": "packet"},
        headers=headers,
    )
    assert unit_err.status_code == 409
    assert unit_err.json()["error"]["code"] == "UNIT_MISMATCH"

    # 6. Stock corrections need a non-sale reason
    no_reason = await client.post(
        "/api/v1/inventory/adjustments",
        json={"product_id": sugar_id, "operation": "remove_stock", "quantity": "1",
              "unit_code": "kg"},
        headers=headers,
    )
    assert no_reason.status_code == 422

    # 7. Removing more than is available is caught at preview (asked in Urdu); Save is refused
    over = await client.post(
        "/api/v1/inventory/adjustments",
        json={"product_id": sugar_id, "operation": "remove_stock", "quantity": "50",
              "unit_code": "kg", "reason_code": "spoiled"},
        headers=headers,
    )
    assert over.status_code == 200
    assert over.json()["status"] == "needs_clarification"
    assert over.json()["clarification_message"].startswith("صرف")
    over_save = await client.post(
        f"/api/v1/commands/{over.json()['id']}/save",
        headers={**headers, "Idempotency-Key": "key-rem-fail"},
    )
    assert over_save.status_code == 409
    assert over_save.json()["error"]["code"] == "INVALID_COMMAND_STATE"

    # 8. Valid non-sale removal
    removed = await adjust_stock(
        client,
        headers,
        {"product_id": sugar_id, "operation": "remove_stock", "quantity": "10.000",
         "unit_code": "kg", "reason_code": "spoiled"},
        "key-rem-0001",
    )
    assert Decimal(removed["new_stock"]) == Decimal("4.750")

    # 9. Low-stock now includes BOTH sugar (4.750 <= 5.000) and soap (3 <= 5)
    low_resp = await client.get("/api/v1/inventory/low-stock", headers=headers)
    assert low_resp.status_code == 200
    assert len(low_resp.json()) == 2

    # 10. Summary separates kg and piece buckets
    summary = (await client.get("/api/v1/inventory/summary", headers=headers)).json()
    assert summary["low_stock_count"] == 2
    buckets = {b["unit_code"]: Decimal(b["total_stock"]) for b in summary["totals_by_unit"]}
    assert buckets == {"kg": Decimal("4.750"), "piece": Decimal("3.000")}

    # 11. Recount to the same value is a no-op; recount upward needs a unit cost
    noop = await adjust_stock(
        client,
        headers,
        {"product_id": sugar_id, "operation": "set_stock", "quantity": "4.750",
         "unit_code": "kg", "reason_code": "count_correction"},
        "key-set-noop",
    )
    assert noop["no_op"] is True

    set_result = await adjust_stock(
        client,
        headers,
        {"product_id": sugar_id, "operation": "set_stock", "quantity": "20",
         "unit_code": "kg", "reason_code": "count_correction", "unit_cost": "100"},
        "key-set-0001",
    )
    assert Decimal(set_result["quantity_change"]) == Decimal("15.250")
    assert Decimal(set_result["new_stock"]) == Decimal("20.000")


@pytest.mark.integration
async def test_concurrent_stock_updates_preserve_exact_balance(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers, biz_id, user_id, sugar_id, _soap_id = await _setup_vendor_with_products(client)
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
                unit_cost=Decimal("100"),
                reason="concurrent_test",
            )

    # Initial stock is 10.500; run 10 concurrent +2.000 additions => expected 30.500
    await asyncio.gather(*(worker_add(Decimal("2.000")) for _ in range(10)))
    await engine.dispose()

    prod_resp = await client.get(f"/api/v1/products/{sugar_id}", headers=headers)
    assert prod_resp.status_code == 200
    assert Decimal(prod_resp.json()["current_stock"]) == Decimal("30.500")
