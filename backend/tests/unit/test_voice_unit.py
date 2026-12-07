"""Unit tests for Milestone 5 voice validation, STT providers, and language identification."""

import io
import wave

import httpx
import pytest

from app.core.exceptions import BadRequestError, ExternalProviderError, ValidationAppError
from app.modules.voice.provider import (
    AudioInput,
    CloudHttpSpeechToTextProvider,
    MockSpeechToTextProvider,
)
from app.modules.voice.service import SpeechToTextService


def _make_wav_bytes(duration_seconds: float, sample_rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\x00\x00" * int(sample_rate * duration_seconds))
    return buf.getvalue()


@pytest.mark.unit
def test_validate_audio_rejects_empty_oversize_bad_mime_and_long_wav() -> None:
    svc = SpeechToTextService(provider=MockSpeechToTextProvider())

    with pytest.raises(BadRequestError, match="empty"):
        svc.validate_audio(content=b"", filename="a.wav", content_type="audio/wav")

    with pytest.raises(ValidationAppError, match="Unsupported audio MIME"):
        svc.validate_audio(content=b"1234", filename="a.txt", content_type="text/plain")

    with pytest.raises(BadRequestError, match="exceeds maximum allowed size"):
        svc.validate_audio(
            content=b"x" * (11 * 1024 * 1024),
            filename="big.mp3",
            content_type="audio/mpeg",
        )

    long_wav = _make_wav_bytes(125.0)
    with pytest.raises(BadRequestError, match="duration exceeds"):
        svc.validate_audio(content=long_wav, filename="long.wav", content_type="audio/wav")

    valid_wav = _make_wav_bytes(2.0)
    validated = svc.validate_audio(
        content=valid_wav,
        filename="ok.wav",
        content_type="audio/wav",
    )
    assert validated.duration_seconds == pytest.approx(2.0, abs=0.05)


@pytest.mark.unit
async def test_mock_stt_provider_and_language_identification() -> None:
    svc = SpeechToTextService(provider=MockSpeechToTextProvider())

    urdu_audio = AudioInput(
        content="MOCK_TRANSCRIPT:چینی میں پانچ کلو شامل کر دو۔".encode(),
        filename="cmd.webm",
        content_type="audio/webm",
    )
    res_ur = await svc.transcribe_audio(urdu_audio)
    assert res_ur.is_mock is True
    assert res_ur.detected_language == "ur"
    assert "چینی" in res_ur.transcript

    roman_audio = AudioInput(
        content=b"MOCK_TRANSCRIPT:Cheeni mein 5 kilo add kar do.",
        filename="cmd.webm",
        content_type="audio/webm",
    )
    res_roman = await svc.transcribe_audio(roman_audio)
    assert res_roman.detected_language == "ur-Latn"


@pytest.mark.unit
async def test_cloud_http_stt_provider_handles_success_and_failure() -> None:
    def _ok_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/audio/transcriptions")
        return httpx.Response(200, json={"text": "Add 5 kg sugar", "language": "en"})

    transport = httpx.MockTransport(_ok_handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        provider = CloudHttpSpeechToTextProvider(
            base_url="https://api.example.com/v1",
            api_key="test-key",
            http_client=http_client,
        )
        result = await provider.transcribe(
            AudioInput(content=b"RIFFdata", filename="a.wav", content_type="audio/wav")
        )
        assert result.transcript == "Add 5 kg sugar"
        assert result.is_mock is False

    # Missing credentials fails explicitly rather than falling back to mock
    unconfigured = CloudHttpSpeechToTextProvider(base_url="", api_key="")
    with pytest.raises(ExternalProviderError):
        await unconfigured.transcribe(
            AudioInput(content=b"data", filename="a.wav", content_type="audio/wav")
        )
