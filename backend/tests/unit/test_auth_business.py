"""Unit tests for Milestone 2 authentication security and role authorization."""

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.modules.auth.schemas import LoginRequest, RegisterRequest
from app.modules.business.service import BusinessService
from app.shared.enums import BusinessRole


@pytest.mark.unit
def test_argon2id_password_hashing_and_verification() -> None:
    hashed = hash_password("StrongPass123!")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPass123!", hashed) is False


@pytest.mark.unit
def test_jwt_access_token_roundtrip_and_invalid_token() -> None:
    user_id = uuid.uuid4()
    token, expires_in = create_access_token(user_id)
    assert expires_in > 0
    assert decode_access_token(token) == user_id

    with pytest.raises(UnauthorizedError):
        decode_access_token("not.a.valid.jwt")


@pytest.mark.unit
def test_refresh_token_hashing_is_deterministic_and_non_plaintext() -> None:
    raw = generate_refresh_token()
    hashed = hash_refresh_token(raw)
    assert raw != hashed
    assert len(hashed) == 64
    assert hash_refresh_token(raw) == hashed


@pytest.mark.unit
def test_register_requires_email_or_phone() -> None:
    with pytest.raises(ValueError, match="At least one login identifier"):
        RegisterRequest(full_name="Ali Khan", password="Password123!")

    req_phone = RegisterRequest(
        full_name="Ali Khan",
        phone="+92 300-1234567",
        password="Password123!",
    )
    assert req_phone.phone == "+923001234567"

    req_email = RegisterRequest(
        full_name="Sara Ahmed",
        email="Sara@Example.COM",
        password="Password123!",
    )
    assert req_email.email == "sara@example.com"


@pytest.mark.unit
def test_login_request_accepts_identifier_or_email_or_phone() -> None:
    r1 = LoginRequest(email="Vendor@Test.COM", password="secret")
    assert r1.identifier == "vendor@test.com"

    r2 = LoginRequest(phone="+92 300 5551234", password="secret")
    assert r2.identifier == "+923005551234"


@pytest.mark.unit
def test_business_role_validation() -> None:
    staff_member = SimpleNamespace(
        id=uuid.uuid4(),
        business_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        role=BusinessRole.STAFF.value,
        is_active=True,
        created_at=datetime.now(UTC),
    )
    BusinessService.validate_role(staff_member, (BusinessRole.OWNER, BusinessRole.STAFF))  # type: ignore[arg-type]

    with pytest.raises(ForbiddenError):
        BusinessService.validate_role(staff_member, (BusinessRole.OWNER, BusinessRole.MANAGER))  # type: ignore[arg-type]
