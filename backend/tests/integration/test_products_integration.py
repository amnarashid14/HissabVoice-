"""Integration tests for Milestone 3 product CRUD, aliases, matching, and isolation."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.products.service import ProductService


async def _register_and_create_business(
    client: AsyncClient,
    *,
    email: str,
    biz_name: str,
) -> tuple[dict[str, str], str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Vendor User", "email": email, "password": "Password123!"},
    )
    token = reg.json()["access_token"]
    biz = await client.post(
        "/api/v1/businesses",
        json={"name": biz_name, "business_type": "general_trade"},
        headers={"Authorization": f"Bearer {token}"},
    )
    biz_id = biz.json()["business"]["id"]
    return {"Authorization": f"Bearer {token}", "X-Business-Id": biz_id}, biz_id


@pytest.mark.integration
async def test_product_crud_aliases_search_and_soft_deactivation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers, biz_id = await _register_and_create_business(
        client,
        email="shop1@example.com",
        biz_name="Shop One",
    )

    # Create Cooking Oil with Urdu & Roman Urdu aliases
    create_resp = await client.post(
        "/api/v1/products",
        json={
            "name": "Cooking Oil",
            "category": "Pantry",
            "sku": "OIL-001",
            "unit_code": "litre",
            "low_stock_threshold": "5",
            "purchase_price": "450.00",
            "selling_price": "520.00",
            "aliases": ["تیل", "Tel"],
        },
        headers=headers,
    )
    assert create_resp.status_code == 201
    oil = create_resp.json()
    assert oil["name"] == "Cooking Oil"
    assert len(oil["aliases"]) == 2

    # Duplicate SKU within same business fails with 409
    dup_sku = await client.post(
        "/api/v1/products",
        json={"name": "Another Oil", "sku": "OIL-001", "unit_code": "litre"},
        headers=headers,
    )
    assert dup_sku.status_code == 409

    # Add another alias via POST /products/{id}/aliases
    alias_resp = await client.post(
        f"/api/v1/products/{oil['id']}/aliases",
        json={"alias": "Khana Pakanay Ka Tel", "language": "ur-Latn"},
        headers=headers,
    )
    assert alias_resp.status_code == 201

    # Create Mustard Oil so "oil" is ambiguous
    mustard_resp = await client.post(
        "/api/v1/products",
        json={"name": "Mustard Oil", "unit_code": "litre"},
        headers=headers,
    )
    assert mustard_resp.status_code == 201

    # Search with pagination
    list_resp = await client.get(
        "/api/v1/products",
        params={"search": "تیل", "page": 1, "page_size": 10},
        headers=headers,
    )
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["items"][0]["id"] == oil["id"]

    # Match via service: exact alias match vs ambiguous "oil" vs unknown "tea"
    import uuid

    prod_service = ProductService(db_session)
    exact_match = await prod_service.match_product(uuid.UUID(biz_id), "تیل")
    assert exact_match.status == "exact"
    assert exact_match.product is not None
    assert str(exact_match.product.id) == oil["id"]

    ambig_match = await prod_service.match_product(uuid.UUID(biz_id), "oil")
    assert ambig_match.status == "ambiguous"
    assert len(ambig_match.candidates) == 2

    not_found = await prod_service.match_product(uuid.UUID(biz_id), "tea")
    assert not_found.status == "not_found"

    # Update & soft-deactivate
    patch_resp = await client.patch(
        f"/api/v1/products/{oil['id']}",
        json={"selling_price": "540.00"},
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["selling_price"] == "540.00"

    del_resp = await client.delete(f"/api/v1/products/{oil['id']}", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["is_active"] is False

    # Hidden from default active list unless include_inactive=true
    active_list = await client.get("/api/v1/products", headers=headers)
    assert active_list.json()["total"] == 1
    all_list = await client.get(
        "/api/v1/products",
        params={"include_inactive": "true"},
        headers=headers,
    )
    assert all_list.json()["total"] == 2


@pytest.mark.integration
async def test_products_are_isolated_across_businesses(client: AsyncClient) -> None:
    headers_a, _ = await _register_and_create_business(
        client,
        email="owner_a@example.com",
        biz_name="Business A",
    )
    headers_b, _ = await _register_and_create_business(
        client,
        email="owner_b@example.com",
        biz_name="Business B",
    )

    prod_a = await client.post(
        "/api/v1/products",
        json={"name": "Sugar", "sku": "SUG-1", "unit_code": "kg"},
        headers=headers_a,
    )
    assert prod_a.status_code == 201
    prod_a_id = prod_a.json()["id"]

    # Business B can reuse same SKU and cannot see Business A's product
    prod_b = await client.post(
        "/api/v1/products",
        json={"name": "Sugar", "sku": "SUG-1", "unit_code": "kg"},
        headers=headers_b,
    )
    assert prod_b.status_code == 201

    cross_get = await client.get(f"/api/v1/products/{prod_a_id}", headers=headers_b)
    assert cross_get.status_code == 404
