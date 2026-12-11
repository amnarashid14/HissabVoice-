"""Unit tests for Groq / OpenRouter provider resolution and fallback behaviour."""

import httpx
import pytest

from app.core.ai_providers import resolve_endpoints
from app.core.config import Settings
from app.core.exceptions import ExternalProviderError
from app.modules.ai.provider import (
    CloudHttpCommandParser,
    FallbackCommandParser,
    build_command_parser,
)
from app.modules.voice.provider import (
    AudioInput,
    CloudHttpSpeechToTextProvider,
    FallbackSpeechToTextProvider,
    build_stt_provider,
)


def _settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, **overrides)  # type: ignore[call-arg]


@pytest.mark.unit
def test_groq_primary_with_openrouter_fallback_resolves_preset_urls() -> None:
    cfg = _settings(
        llm_provider="groq",
        llm_fallback_provider="openrouter",
        groq_api_key="gk",
        openrouter_api_key="ok",
        openrouter_app_url="https://hissabvoice.example",
    )
    groq, openrouter = resolve_endpoints("llm", cfg)
    assert groq.base_url == "https://api.groq.com/openai/v1"
    assert groq.model == "openai/gpt-oss-120b"
    assert openrouter.base_url == "https://openrouter.ai/api/v1"
    assert openrouter.headers["HTTP-Referer"] == "https://hissabvoice.example"

    parser = build_command_parser(cfg)
    assert isinstance(parser, FallbackCommandParser)
    assert parser.name == "groq_llm"


@pytest.mark.unit
def test_groq_stt_uses_whisper_and_skips_unconfigured_fallback() -> None:
    cfg = _settings(
        stt_provider="groq", stt_fallback_provider="openrouter", groq_api_key="gk"
    )
    endpoints = resolve_endpoints("stt", cfg)
    assert [e.name for e in endpoints] == ["groq"]
    assert endpoints[0].model == "whisper-large-v3"
    provider = build_stt_provider(cfg)
    assert isinstance(provider, CloudHttpSpeechToTextProvider)


@pytest.mark.unit
def test_production_requires_key_for_selected_provider() -> None:
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        _settings(
            app_env="production",
            jwt_secret_key="x" * 40,
            llm_provider="groq",
            stt_provider="groq",
        )


@pytest.mark.unit
async def test_command_parser_falls_back_when_primary_provider_fails() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "groq" in str(request.url):
            return httpx.Response(503, json={"error": "down"})
        assert request.headers["X-Title"] == "HissabVoice"
        content = '{"intent": "check_low_stock", "confidence": 0.9}'
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    parser = FallbackCommandParser(
        [
            CloudHttpCommandParser(
                base_url="https://api.groq.com/openai/v1",
                api_key="gk",
                http_client=client,
                provider_name="groq",
            ),
            CloudHttpCommandParser(
                base_url="https://openrouter.ai/api/v1",
                api_key="ok",
                http_client=client,
                provider_name="openrouter",
                extra_headers={"X-Title": "HissabVoice"},
            ),
        ]
    )
    parsed = await parser.interpret("low stock?")
    assert parsed.intent.value == "check_low_stock"
    assert parser.last_provider_name == "openrouter_llm"


@pytest.mark.unit
async def test_stt_fallback_and_language_mapping() -> None:
    seen: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode("latin-1")
        seen.append({"url": str(request.url), "has_lang": 'name="language"' in body})
        if "groq" in str(request.url):
            return httpx.Response(500)
        return httpx.Response(200, json={"text": "چینی پانچ کلو", "language": "urdu"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    stt = FallbackSpeechToTextProvider(
        [
            CloudHttpSpeechToTextProvider(
                base_url="https://api.groq.com/openai/v1", api_key="g", model="whisper-large-v3",
                http_client=client, provider_name="groq",
            ),
            CloudHttpSpeechToTextProvider(
                base_url="https://openrouter.ai/api/v1", api_key="o", model="some/whisper",
                http_client=client, provider_name="openrouter",
            ),
        ]
    )
    audio = AudioInput(content=b"abc", filename="a.webm", content_type="audio/webm")
    result = await stt.transcribe(audio, language_hint="ur-Latn")
    assert result.transcript == "چینی پانچ کلو"
    assert result.provider_name == "openrouter_stt"
    assert not any(item["has_lang"] for item in seen)  # ur-Latn => auto-detect

    with pytest.raises(ExternalProviderError):
        await FallbackSpeechToTextProvider(stt.providers[:1]).transcribe(audio)


@pytest.mark.unit
async def test_deepgram_stt_sends_raw_audio_with_urdu_language() -> None:
    from app.modules.voice.provider import DeepgramSpeechToTextProvider

    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers["Authorization"]
        captured["body"] = request.content
        return httpx.Response(
            200,
            json={"results": {"channels": [{"alternatives": [{"transcript": "چینی دو کلو"}]}]}},
        )

    stt = DeepgramSpeechToTextProvider(
        api_key="dk", http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    audio = AudioInput(content=b"RIFFdata", filename="a.wav", content_type="audio/wav")
    result = await stt.transcribe(audio, language_hint="ur-Latn")
    assert result.transcript == "چینی دو کلو"
    assert "model=nova-3" in str(captured["url"]) and "language=ur" in str(captured["url"])
    assert captured["auth"] == "Token dk"
    assert captured["body"] == b"RIFFdata"


@pytest.mark.unit
async def test_tts_deepgram_primary_falls_back_to_groq() -> None:
    from app.modules.voice.tts import (
        DeepgramTextToSpeechProvider,
        FallbackTextToSpeechProvider,
        GroqTextToSpeechProvider,
        build_tts_provider,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if "deepgram" in str(request.url):
            return httpx.Response(500)
        assert request.url.path.endswith("/audio/speech")
        return httpx.Response(200, content=b"WAVBYTES")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    tts = FallbackTextToSpeechProvider(
        [
            DeepgramTextToSpeechProvider(api_key="d", model="flux-x-ur", http_client=client),
            GroqTextToSpeechProvider(api_key="g", model="m", voice="troy", http_client=client),
        ]
    )
    audio = await tts.synthesize("فروخت محفوظ ہو گئی۔")
    assert audio.content == b"WAVBYTES"
    assert audio.provider_name == "groq_tts"

    cfg = _settings(
        tts_provider="deepgram",
        tts_fallback_provider="groq",
        deepgram_api_key="d",
        deepgram_tts_model="flux-x-ur",
        groq_api_key="g",
    )
    assert isinstance(build_tts_provider(cfg), FallbackTextToSpeechProvider)
