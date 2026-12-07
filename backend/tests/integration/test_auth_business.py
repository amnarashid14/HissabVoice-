"""Integration tests for Milestone 2 authentication and business management."""

import pytest
from httpx import AsyncClient


@pytest.mark.integration
async def test_register_login_me_and_refresh_token_rotation(client: AsyncClient) -> None:
    # 1. Register by email
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Tariq Mahmood",
            "email": "tariq@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    assert reg_data["user"]["email"] == "tariq@example.com"
    assert "access_token" in reg_data
    assert "refresh_token" in reg_data

    # 2. Duplicate registration returns 409
    dup_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Tariq Clone",
            "email": "TARIQ@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert dup_resp.status_code == 409

    # 3. Login
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "tariq@example.com", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200
    tokens = login_resp.json()

    # 4. /auth/me with access token
    me_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["full_name"] == "Tariq Mahmood"

    # 5. Refresh token rotation
    refresh_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_resp.status_code == 200
    new_tokens = refresh_resp.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    # 6. Reuse of old rotated refresh token is rejected (401) and revokes family
    reuse_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert reuse_resp.status_code == 401
    assert reuse_resp.json()["error"]["code"] == "REFRESH_TOKEN_REUSED"

    # Even the newly rotated token is now revoked due to reuse detection
    post_reuse_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_tokens["refresh_token"]},
    )
    assert post_reuse_resp.status_code == 401


@pytest.mark.integration
async def test_business_creation_membership_roles_and_isolation(client: AsyncClient) -> None:
    # Register owner and another user (staff) and an outsider
    owner_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Owner Vendor",
            "phone": "+923001112233",
            "password": "Password123!",
        },
    )
    owner_token = owner_reg.json()["access_token"]

    staff_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Staff Helper",
            "email": "staff@example.com",
            "password": "Password123!",
        },
    )
    staff_token = staff_reg.json()["access_token"]

    outsider_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Outsider Vendor",
            "email": "outsider@example.com",
            "password": "Password123!",
        },
    )
    outsider_token = outsider_reg.json()["access_token"]

    # Create business (arbitrary vendor category, not restricted to grocery)
    biz_resp = await client.post(
        "/api/v1/businesses",
        json={
            "name": "Karachi Hardware & Tools",
            "business_type": "hardware_store",
            "country_code": "pk",
            "default_currency": "pkr",
            "timezone": "Asia/Karachi",
        },
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert biz_resp.status_code == 201
    biz_data = biz_resp.json()
    assert biz_data["role"] == "owner"
    assert biz_data["business"]["country_code"] == "PK"
    assert biz_data["business"]["default_currency"] == "PKR"
    biz_id = biz_data["business"]["id"]

    # Owner adds staff member
    add_member_resp = await client.post(
        "/api/v1/businesses/current/members",
        json={"email": "staff@example.com", "role": "staff"},
        headers={
            "Authorization": f"Bearer {owner_token}",
            "X-Business-Id": biz_id,
        },
    )
    assert add_member_resp.status_code == 201
    assert add_member_resp.json()["role"] == "staff"

    # Staff can view current business & members
    staff_curr = await client.get(
        "/api/v1/businesses/current",
        headers={
            "Authorization": f"Bearer {staff_token}",
            "X-Business-Id": biz_id,
        },
    )
    assert staff_curr.status_code == 200
    assert staff_curr.json()["name"] == "Karachi Hardware & Tools"

    # Staff CANNOT update business profile (requires owner or manager)
    staff_patch = await client.patch(
        "/api/v1/businesses/current",
        json={"name": "Hijacked Name"},
        headers={
            "Authorization": f"Bearer {staff_token}",
            "X-Business-Id": biz_id,
        },
    )
    assert staff_patch.status_code == 403
    assert staff_patch.json()["error"]["code"] == "INSUFFICIENT_ROLE"

    # Outsider CANNOT access business
    outsider_get = await client.get(
        "/api/v1/businesses/current",
        headers={
            "Authorization": f"Bearer {outsider_token}",
            "X-Business-Id": biz_id,
        },
    )
    assert outsider_get.status_code == 403
    assert outsider_get.json()["error"]["code"] == "BUSINESS_ACCESS_DENIED"
