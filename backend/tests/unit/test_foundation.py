"""Unit tests for Milestone 1 foundation modules."""

import pytest

from app.core.config import Settings, normalize_asyncpg_url
from app.core.exceptions import AppError, InsufficientStockError, build_error_payload
from app.core.logging import redact_sensitive
from app.shared.utilities import normalize_name


@pytest.mark.unit
def test_normalize_asyncpg_url_neon_sslmode() -> None:
    url, connect_args = normalize_asyncpg_url(
        "postgresql://user:pass@ep-cool.neon.tech/neondb?sslmode=require&channel_binding=require"
    )
    assert url == "postgresql+asyncpg://user:pass@ep-cool.neon.tech/neondb"
    assert connect_args == {"ssl": "require"}


@pytest.mark.unit
def test_production_rejects_mock_ai_or_default_secret() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            jwt_secret_key="short",
            stt_provider="cloud_http",
            llm_provider="cloud_http",
        )

    with pytest.raises(ValueError, match="Mock AI providers"):
        Settings(
            app_env="production",
            jwt_secret_key="x" * 40,
            stt_provider="mock",
            llm_provider="cloud_http",
        )


@pytest.mark.unit
def test_error_envelope_structure() -> None:
    err = InsufficientStockError(available_stock="5", requested_quantity="8")
    payload = build_error_payload(err.code, err.message, err.details)
    assert payload == {
        "error": {
            "code": "INSUFFICIENT_STOCK",
            "message": "Not enough stock available.",
            "details": {"available_stock": "5", "requested_quantity": "8"},
        }
    }
    assert isinstance(err, AppError)


@pytest.mark.unit
def test_redact_sensitive_masks_secrets() -> None:
    cleaned = redact_sensitive(
        {
            "user": "ali",
            "password": "secret",
            "nested": {"api_key": "12345", "note": "ok"},
        }
    )
    assert cleaned["user"] == "ali"
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"]["api_key"] == "[REDACTED]"
    assert cleaned["nested"]["note"] == "ok"


@pytest.mark.unit
def test_normalize_name_preserves_urdu_and_normalizes_whitespace() -> None:
    assert normalize_name("  Cooking   Oil  ") == "cooking oil"
    assert normalize_name(" تیل  ") == "تیل"
