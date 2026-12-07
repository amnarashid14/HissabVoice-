"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_asyncpg_url(raw_url: str) -> tuple[str, dict[str, object]]:
    """Normalize PostgreSQL URLs (including Neon libpq-style URLs) for asyncpg.

    Converts ``postgresql://`` or ``postgres://`` to ``postgresql+asyncpg://`` and
    translates libpq ``sslmode`` parameters into asyncpg ``connect_args``.
    """
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    parsed = urlparse(url)
    query = parse_qs(parsed.query, keep_blank_values=True)
    connect_args: dict[str, object] = {}

    ssl_modes = query.pop("sslmode", None)
    ssl_flags = query.pop("ssl", None)
    # asyncpg does not accept libpq's channel_binding parameter in the query string
    query.pop("channel_binding", None)

    ssl_value = (ssl_modes[0] if ssl_modes else None) or (ssl_flags[0] if ssl_flags else None)
    if ssl_value:
        normalized_ssl = ssl_value.lower()
        if normalized_ssl in {"require", "verify-ca", "verify-full", "true", "1"}:
            connect_args["ssl"] = "require"
        elif normalized_ssl in {"disable", "false", "0"}:
            connect_args["ssl"] = False

    clean_query = urlencode({k: v[0] for k, v in query.items()})
    clean_url = urlunparse(parsed._replace(query=clean_query))
    return clean_url, connect_args


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Hissab Voice API"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/hissab_voice"
    database_pool_size: int = 5
    database_max_overflow: int = 10
    database_echo: bool = False

    # Security / JWT
    jwt_secret_key: str = "change-me-in-production-use-at-least-32-random-bytes"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30

    # Audio validation
    max_audio_file_size_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_audio_duration_seconds: int = 120
    allowed_audio_mime_types: list[str] = Field(
        default_factory=lambda: [
            "audio/wav",
            "audio/x-wav",
            "audio/mpeg",
            "audio/mp3",
            "audio/mp4",
            "audio/m4a",
            "audio/x-m4a",
            "audio/ogg",
            "audio/webm",
            "audio/flac",
        ]
    )

    # AI providers
    stt_provider: Literal["mock", "cloud_http"] = "mock"
    stt_api_base_url: str = ""
    stt_api_key: str = ""
    stt_model: str = "whisper-1"
    stt_timeout_seconds: float = 30.0

    llm_provider: Literal["mock", "cloud_http"] = "mock"
    llm_api_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 30.0

    # Rate limiting
    rate_limit_enabled: bool = True
    rate_limit_login_max_requests: int = 10
    rate_limit_login_window_seconds: int = 60
    rate_limit_ai_max_requests: int = 30
    rate_limit_ai_window_seconds: int = 60

    # Idempotency
    idempotency_ttl_hours: int = 24

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        """Prevent unsafe defaults in production."""
        if self.app_env == "production":
            if (
                len(self.jwt_secret_key) < 32
                or self.jwt_secret_key.startswith("change-me-in-production")
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be a strong secret (>=32 chars) in production."
                )
            if self.stt_provider == "mock" or self.llm_provider == "mock":
                raise ValueError(
                    "Mock AI providers cannot be used when APP_ENV=production."
                )
        return self

    @property
    def sqlalchemy_database_url_and_args(self) -> tuple[str, dict[str, object]]:
        """Return normalized asyncpg database URL and connect_args."""
        return normalize_asyncpg_url(self.database_url)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
