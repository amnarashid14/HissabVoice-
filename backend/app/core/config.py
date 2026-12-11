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
    # mock: rule-based dev/test fake (rejected in production)
    # groq / openrouter: hosted OpenAI-compatible APIs; only the API key is required
    # cloud_http: any other OpenAI-compatible API via *_API_BASE_URL / *_API_KEY / *_MODEL
    stt_provider: Literal["mock", "cloud_http", "groq", "openrouter", "deepgram"] = "mock"
    stt_fallback_provider: Literal["cloud_http", "groq", "openrouter", "deepgram"] | None = None
    stt_api_base_url: str = ""
    stt_api_key: str = ""
    stt_model: str = "whisper-1"
    stt_timeout_seconds: float = 30.0

    llm_provider: Literal["mock", "cloud_http", "groq", "openrouter"] = "mock"
    llm_fallback_provider: Literal["cloud_http", "groq", "openrouter"] | None = None
    llm_api_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 30.0

    # Groq (https://console.groq.com)
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_llm_model: str = "openai/gpt-oss-120b"
    groq_stt_model: str = "whisper-large-v3"

    # Text-to-speech for spoken replies: mock | deepgram | groq
    tts_provider: Literal["mock", "deepgram", "groq"] = "mock"
    tts_fallback_provider: Literal["deepgram", "groq"] | None = None
    tts_timeout_seconds: float = 30.0
    tts_max_characters: int = 1000

    # Deepgram (https://console.deepgram.com)
    deepgram_api_key: str = ""
    deepgram_base_url: str = "https://api.deepgram.com"
    deepgram_stt_model: str = "nova-3"
    # Vendors speak Urdu (written Roman Urdu is still spoken Urdu); "en" for English-only.
    deepgram_stt_language: str = "ur"
    # Urdu voices are Flux TTS models named flux-<voice>-ur on /v2/speak. Pick a voice ID
    # from Deepgram's Flux voice catalogue; Aura-2 (/v1/speak) has no Urdu voices.
    deepgram_tts_model: str = ""
    deepgram_tts_path: str = "/v2/speak"

    # Groq TTS currently offers English and Arabic voices only (no Urdu).
    groq_tts_model: str = "canopylabs/orpheus-v1-english"
    groq_tts_voice: str = "troy"

    # OpenRouter (https://openrouter.ai)
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_llm_model: str = "openai/gpt-oss-120b"
    # OpenRouter transcription model IDs vary; set one from
    # GET /api/v1/models?output_modalities=transcription before using it for STT.
    openrouter_stt_model: str = ""
    openrouter_app_url: str = ""
    openrouter_app_title: str = "HissabVoice"

    # LangGraph agents
    # deterministic: specialists map the interpreted intent to one tool call (default; no
    #   extra LLM call). llm: specialists ask the tool-calling LLM to choose the tool call,
    #   which is accepted only if it matches the orchestrator's intent.
    agent_planner: Literal["deterministic", "llm"] = "deterministic"
    agent_explanations_enabled: bool = True

    # Rate limiting
    rate_limit_enabled: bool = True
    rate_limit_login_max_requests: int = 10
    rate_limit_login_window_seconds: int = 60
    rate_limit_ai_max_requests: int = 30
    rate_limit_ai_window_seconds: int = 60

    # Weekly report scheduler (in-process). Disable on all but one instance, or use
    # `python -m app.jobs.weekly_reports` from cron instead.
    scheduler_enabled: bool = False
    scheduler_interval_minutes: int = 60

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
        for provider in (
            self.stt_provider,
            self.stt_fallback_provider,
            self.llm_provider,
            self.llm_fallback_provider,
            self.tts_provider,
            self.tts_fallback_provider,
        ):
            if (
                provider == "deepgram"
                and not self.deepgram_api_key
                and self.app_env == "production"
            ):
                raise ValueError(
                    "DEEPGRAM_API_KEY is required when a Deepgram provider is selected."
                )
            if provider == "groq" and not self.groq_api_key and self.app_env == "production":
                raise ValueError("GROQ_API_KEY is required when a Groq provider is selected.")
            if (
                provider == "openrouter"
                and not self.openrouter_api_key
                and self.app_env == "production"
            ):
                raise ValueError(
                    "OPENROUTER_API_KEY is required when an OpenRouter provider is selected."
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
