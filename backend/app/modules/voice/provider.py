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

    name = "mock_stt"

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
        extra_headers: dict[str, str] | None = None,
        provider_name: str = "cloud_http",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client
        self.extra_headers = extra_headers or {}
        self.name = f"{provider_name}_stt"

    async def transcribe(
        self,
        audio_file: AudioInput,
        language_hint: str | None = None,
    ) -> SpeechToTextResult:
        if not self.base_url or not self.api_key or not self.model:
            raise ExternalProviderError(
                message="Cloud STT provider credentials, base URL, or model are not configured.",
                code="STT_NOT_CONFIGURED",
                status_code=503,
            )

        endpoint = f"{self.base_url}/audio/transcriptions"
        headers = {**self.extra_headers, "Authorization": f"Bearer {self.api_key}"}
        data: dict[str, str] = {"model": self.model, "response_format": "verbose_json"}
        # Whisper-style APIs accept ISO-639-1 codes only; "ur-Latn"/"mixed" mean auto-detect.
        iso_language = (language_hint or "").split("-")[0].lower()
        if iso_language in {"ur", "en"} and language_hint in {"ur", "en"}:
            data["language"] = iso_language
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
            provider_name=self.name,
            is_mock=False,
            metadata={"model": self.model},
        )


class DeepgramSpeechToTextProvider(SpeechToTextProvider):
    """Deepgram pre-recorded transcription (``POST /v1/listen``) with raw audio bytes."""

    name = "deepgram_stt"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.deepgram.com",
        model: str = "nova-3",
        default_language: str = "ur",
        timeout_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.default_language = default_language
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    async def transcribe(
        self,
        audio_file: AudioInput,
        language_hint: str | None = None,
    ) -> SpeechToTextResult:
        if not self.api_key:
            raise ExternalProviderError(
                message="Deepgram API key is not configured.",
                code="STT_NOT_CONFIGURED",
                status_code=503,
            )
        language = language_hint if language_hint in {"ur", "en"} else self.default_language
        params = {"model": self.model, "language": language, "smart_format": "true"}
        headers = {
            "Authorization": f"Token {self.api_key}",
            "Content-Type": audio_file.content_type,
        }
        endpoint = f"{self.base_url}/v1/listen"
        try:
            if self._http_client is not None:
                response = await self._http_client.post(
                    endpoint,
                    params=params,
                    headers=headers,
                    content=audio_file.content,
                    timeout=self.timeout_seconds,
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.post(
                        endpoint, params=params, headers=headers, content=audio_file.content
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
            channel = response.json()["results"]["channels"][0]
            transcript = str(channel["alternatives"][0]["transcript"]).strip()
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ExternalProviderError(
                message="Speech-to-Text provider returned an unexpected response.",
                code="STT_INVALID_RESPONSE",
                status_code=502,
            ) from exc
        if not transcript:
            raise ExternalProviderError(
                message="Speech-to-Text provider returned an empty transcript.",
                code="EMPTY_TRANSCRIPT",
                status_code=502,
            )
        return SpeechToTextResult(
            transcript=transcript,
            detected_language=channel.get("detected_language") or language,
            provider_name=self.name,
            is_mock=False,
            metadata={"model": self.model},
        )


class FallbackSpeechToTextProvider(SpeechToTextProvider):
    """Try each STT provider in order, moving on only when a provider fails."""

    def __init__(self, providers: list[SpeechToTextProvider]) -> None:
        if not providers:
            raise ValueError("At least one STT provider is required.")
        self.providers = providers
        self.name = getattr(providers[0], "name", "stt")

    async def transcribe(
        self,
        audio_file: AudioInput,
        language_hint: str | None = None,
    ) -> SpeechToTextResult:
        last_error: ExternalProviderError | None = None
        for provider in self.providers:
            try:
                return await provider.transcribe(audio_file, language_hint=language_hint)
            except ExternalProviderError as exc:
                last_error = exc
        assert last_error is not None
        raise last_error


def build_stt_provider(settings: Settings | None = None) -> SpeechToTextProvider:
    """Instantiate the configured STT provider (with optional fallback provider)."""
    from app.core.ai_providers import resolve_endpoints

    cfg = settings or get_settings()
    if cfg.stt_provider == "mock":
        if cfg.app_env == "production":
            raise ExternalProviderError(
                message="Mock STT provider cannot be used in production.",
                code="INVALID_PROVIDER_CONFIGURATION",
            )
        return MockSpeechToTextProvider()
    providers: list[SpeechToTextProvider] = []
    for endpoint in resolve_endpoints("stt", cfg):
        if endpoint.name == "deepgram":
            providers.append(
                DeepgramSpeechToTextProvider(
                    api_key=endpoint.api_key,
                    base_url=endpoint.base_url,
                    model=endpoint.model,
                    default_language=cfg.deepgram_stt_language,
                    timeout_seconds=cfg.stt_timeout_seconds,
                )
            )
        else:
            providers.append(
                CloudHttpSpeechToTextProvider(
                    base_url=endpoint.base_url,
                    api_key=endpoint.api_key,
                    model=endpoint.model,
                    timeout_seconds=cfg.stt_timeout_seconds,
                    extra_headers=endpoint.headers,
                    provider_name=endpoint.name,
                )
            )
    return providers[0] if len(providers) == 1 else FallbackSpeechToTextProvider(providers)
