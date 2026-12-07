"""Provider-independent Speech-to-Text (STT) interfaces and implementations."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.core.exceptions import ExternalProviderError


@dataclass(slots=True)
class AudioInput:
    """In-memory validated audio payload (never persisted as raw audio by default)."""

    content: bytes
    filename: str
    content_type: str
    duration_seconds: float | None = None


@dataclass(slots=True)
class SpeechToTextResult:
    """Structured result returned by an STT provider."""

    transcript: str
    detected_language: str | None = None
    provider_name: str = ""
    is_mock: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


class SpeechToTextProvider(ABC):
    """Abstract cloud Speech-to-Text provider interface."""

    @abstractmethod
    async def transcribe(
        self,
        audio_file: AudioInput,
        language_hint: str | None = None,
    ) -> SpeechToTextResult:
        """Transcribe validated audio bytes into text."""
        raise NotImplementedError


class MockSpeechToTextProvider(SpeechToTextProvider):
    """DEVELOPMENT/TEST ONLY mock STT provider.

    Must never be enabled in production. If audio bytes begin with
    ``MOCK_TRANSCRIPT:``, the UTF-8 text after the prefix is returned verbatim so
    automated tests can exercise Urdu, Roman Urdu, and English flows without
    external API calls.
    """

    MOCK_PREFIX = b"MOCK_TRANSCRIPT:"

    async def transcribe(
        self,
        audio_file: AudioInput,
        language_hint: str | None = None,
    ) -> SpeechToTextResult:
        settings = get_settings()
        if settings.app_env == "production":
            raise ExternalProviderError(
                message="Mock STT provider is prohibited in production.",
                code="INVALID_PROVIDER_CONFIGURATION",
            )

        if audio_file.content.startswith(self.MOCK_PREFIX):
            raw_text = audio_file.content[len(self.MOCK_PREFIX) :].decode(
                "utf-8", errors="replace"
            )
            transcript = raw_text.strip()
        else:
            transcript = "Add 5 packets of sugar"

        return SpeechToTextResult(
            transcript=transcript,
            detected_language=language_hint,
            provider_name="mock_stt",
            is_mock=True,
            metadata={"warning": "MOCK_PROVIDER_DEV_TEST_ONLY", "filename": audio_file.filename},
        )


class CloudHttpSpeechToTextProvider(SpeechToTextProvider):
    """Configurable OpenAI-compatible HTTP Speech-to-Text provider."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str = "whisper-1",
        timeout_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    async def transcribe(
        self,
        audio_file: AudioInput,
        language_hint: str | None = None,
    ) -> SpeechToTextResult:
        if not self.base_url or not self.api_key:
            raise ExternalProviderError(
                message="Cloud STT provider credentials or base URL are not configured.",
                code="STT_NOT_CONFIGURED",
                status_code=503,
            )

        endpoint = f"{self.base_url}/audio/transcriptions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        data: dict[str, str] = {"model": self.model}
        if language_hint:
            data["language"] = language_hint
        files = {
            "file": (audio_file.filename, audio_file.content, audio_file.content_type),
        }

        try:
            if self._http_client is not None:
                response = await self._http_client.post(
                    endpoint,
                    headers=headers,
                    data=data,
                    files=files,
                    timeout=self.timeout_seconds,
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.post(
                        endpoint,
                        headers=headers,
                        data=data,
                        files=files,
                    )
        except httpx.TimeoutException as exc:
            raise ExternalProviderError(
                message="Speech recognition request timed out.",
                code="STT_TIMEOUT",
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            raise ExternalProviderError(
                message="Failed to reach Speech-to-Text provider.",
                code="STT_CONNECTION_ERROR",
                status_code=502,
            ) from exc

        if response.status_code >= 400:
            raise ExternalProviderError(
                message="Speech-to-Text provider rejected the transcription request.",
                code="STT_PROVIDER_ERROR",
                status_code=502,
                details={"provider_status": response.status_code},
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise ExternalProviderError(
                message="Speech-to-Text provider returned invalid JSON.",
                code="STT_INVALID_RESPONSE",
                status_code=502,
            ) from exc

        transcript = str(payload.get("text", "")).strip()
        if not transcript:
            raise ExternalProviderError(
                message="Speech-to-Text provider returned an empty transcript.",
                code="EMPTY_TRANSCRIPT",
                status_code=502,
            )

        return SpeechToTextResult(
            transcript=transcript,
            detected_language=payload.get("language") or language_hint,
            provider_name="cloud_http_stt",
            is_mock=False,
            metadata={"model": self.model},
        )


def build_stt_provider(settings: Settings | None = None) -> SpeechToTextProvider:
    """Instantiate the configured STT provider."""
    cfg = settings or get_settings()
    if cfg.stt_provider == "mock":
        if cfg.app_env == "production":
            raise ExternalProviderError(
                message="Mock STT provider cannot be used in production.",
                code="INVALID_PROVIDER_CONFIGURATION",
            )
        return MockSpeechToTextProvider()
    return CloudHttpSpeechToTextProvider(
        base_url=cfg.stt_api_base_url,
        api_key=cfg.stt_api_key,
        model=cfg.stt_model,
        timeout_seconds=cfg.stt_timeout_seconds,
    )
