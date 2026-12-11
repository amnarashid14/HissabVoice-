"""Text-to-speech for spoken vendor replies (Deepgram or Groq), with provider fallback.

Audio is generated on request and streamed back; it is never persisted.
"""

from __future__ import annotations

import io
import wave
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

from app.core.ai_providers import resolve_endpoints
from app.core.config import Settings, get_settings
from app.core.exceptions import ExternalProviderError


@dataclass(slots=True)
class SpeechAudio:
    content: bytes
    content_type: str
    provider_name: str


class TextToSpeechProvider(ABC):
    name = "tts"

    @abstractmethod
    async def synthesize(self, text: str) -> SpeechAudio:
        raise NotImplementedError


def _silent_wav(seconds: float = 0.2, rate: int = 16000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(b"\x00\x00" * int(seconds * rate))
    return buffer.getvalue()


class MockTextToSpeechProvider(TextToSpeechProvider):
    """DEVELOPMENT/TEST ONLY: returns a short silent WAV."""

    name = "mock_tts"

    async def synthesize(self, text: str) -> SpeechAudio:
        if get_settings().app_env == "production":
            raise ExternalProviderError(
                message="Mock TTS provider is prohibited in production.",
                code="INVALID_PROVIDER_CONFIGURATION",
            )
        return SpeechAudio(_silent_wav(), "audio/wav", self.name)


async def _post(
    client: httpx.AsyncClient | None,
    timeout_seconds: float,
    url: str,
    **kwargs: object,
) -> httpx.Response:
    try:
        if client is not None:
            return await client.post(url, timeout=timeout_seconds, **kwargs)  # type: ignore[arg-type]
        async with httpx.AsyncClient(timeout=timeout_seconds) as owned:
            return await owned.post(url, **kwargs)  # type: ignore[arg-type]
    except httpx.TimeoutException as exc:
        raise ExternalProviderError(
            message="Text-to-speech request timed out.", code="TTS_TIMEOUT", status_code=504
        ) from exc
    except httpx.HTTPError as exc:
        raise ExternalProviderError(
            message="Failed to reach text-to-speech provider.",
            code="TTS_CONNECTION_ERROR",
            status_code=502,
        ) from exc


def _check(response: httpx.Response) -> None:
    if response.status_code >= 400 or not response.content:
        raise ExternalProviderError(
            message="Text-to-speech provider returned an error.",
            code="TTS_PROVIDER_ERROR",
            status_code=502,
            details={"provider_status": response.status_code},
        )


class DeepgramTextToSpeechProvider(TextToSpeechProvider):
    """Deepgram speak API. Urdu voices are Flux models (``flux-<voice>-ur``) on /v2/speak."""

    name = "deepgram_tts"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.deepgram.com",
        path: str = "/v2/speak",
        timeout_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.url = f"{base_url.rstrip('/')}/{path.lstrip('/')}"
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    async def synthesize(self, text: str) -> SpeechAudio:
        if not self.api_key or not self.model:
            raise ExternalProviderError(
                message="Deepgram TTS key or voice model (DEEPGRAM_TTS_MODEL) is not configured.",
                code="TTS_NOT_CONFIGURED",
                status_code=503,
            )
        response = await _post(
            self._http_client,
            self.timeout_seconds,
            self.url,
            params={"model": self.model},
            headers={"Authorization": f"Token {self.api_key}"},
            json={"text": text},
        )
        _check(response)
        return SpeechAudio(
            response.content,
            response.headers.get("content-type", "audio/mpeg").split(";")[0],
            self.name,
        )


class GroqTextToSpeechProvider(TextToSpeechProvider):
    """Groq OpenAI-compatible ``/audio/speech`` (English/Arabic voices only)."""

    name = "groq_tts"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        voice: str,
        base_url: str = "https://api.groq.com/openai/v1",
        timeout_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.voice = voice
        self.url = f"{base_url.rstrip('/')}/audio/speech"
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    async def synthesize(self, text: str) -> SpeechAudio:
        if not self.api_key:
            raise ExternalProviderError(
                message="Groq API key is not configured.",
                code="TTS_NOT_CONFIGURED",
                status_code=503,
            )
        response = await _post(
            self._http_client,
            self.timeout_seconds,
            self.url,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "voice": self.voice,
                "input": text,
                "response_format": "wav",
            },
        )
        _check(response)
        return SpeechAudio(response.content, "audio/wav", self.name)


class FallbackTextToSpeechProvider(TextToSpeechProvider):
    def __init__(self, providers: list[TextToSpeechProvider]) -> None:
        self.providers = providers
        self.name = providers[0].name

    async def synthesize(self, text: str) -> SpeechAudio:
        last_error: ExternalProviderError | None = None
        for provider in self.providers:
            try:
                return await provider.synthesize(text)
            except ExternalProviderError as exc:
                last_error = exc
        assert last_error is not None
        raise last_error


def build_tts_provider(settings: Settings | None = None) -> TextToSpeechProvider:
    cfg = settings or get_settings()
    if cfg.tts_provider == "mock":
        return MockTextToSpeechProvider()
    providers: list[TextToSpeechProvider] = []
    for endpoint in resolve_endpoints("tts", cfg):
        if endpoint.name == "deepgram":
            providers.append(
                DeepgramTextToSpeechProvider(
                    api_key=endpoint.api_key,
                    model=endpoint.model,
                    base_url=endpoint.base_url,
                    path=cfg.deepgram_tts_path,
                    timeout_seconds=cfg.tts_timeout_seconds,
                )
            )
        elif endpoint.name == "groq":
            providers.append(
                GroqTextToSpeechProvider(
                    api_key=endpoint.api_key,
                    model=endpoint.model,
                    voice=cfg.groq_tts_voice,
                    base_url=endpoint.base_url,
                    timeout_seconds=cfg.tts_timeout_seconds,
                )
            )
    return providers[0] if len(providers) == 1 else FallbackTextToSpeechProvider(providers)
