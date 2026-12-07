"""Voice validation, transcription, and language identification service."""

import io
import re
import wave

from app.core.config import Settings, get_settings
from app.core.exceptions import BadRequestError, ValidationAppError
from app.modules.voice.provider import (
    AudioInput,
    SpeechToTextProvider,
    SpeechToTextResult,
    build_stt_provider,
)

_URDU_SCRIPT_RE = re.compile(r"[\u0600-\u06FF]")
_ROMAN_URDU_HINTS = frozenset(
    {
        "kar",
        "karo",
        "kardo",
        "do",
        "mein",
        "me",
        "ka",
        "ki",
        "ke",
        "hai",
        "kitna",
        "kitne",
        "kitni",
        "nikaal",
        "nikal",
        "daal",
        "shamil",
        "cheeni",
        "tel",
        "chai",
        "atta",
        "chawal",
        "doodh",
        "kilo",
        "banao",
    }
)
_ALLOWED_EXTENSIONS = frozenset({".wav", ".mp3", ".m4a", ".mp4", ".ogg", ".webm", ".flac"})


class SpeechToTextService:
    """Validates uploaded audio and orchestrates transcription via SpeechToTextProvider."""

    def __init__(
        self,
        provider: SpeechToTextProvider | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.provider = provider or build_stt_provider(self.settings)

    def validate_audio(
        self,
        *,
        content: bytes,
        filename: str | None,
        content_type: str | None,
        duration_seconds: float | None = None,
    ) -> AudioInput:
        if not content:
            raise BadRequestError(
                message="Uploaded audio file is empty.",
                code="EMPTY_AUDIO_FILE",
            )

        if len(content) > self.settings.max_audio_file_size_bytes:
            raise BadRequestError(
                message="Uploaded audio file exceeds maximum allowed size.",
                code="AUDIO_TOO_LARGE",
                details={
                    "max_bytes": self.settings.max_audio_file_size_bytes,
                    "received_bytes": len(content),
                },
            )

        clean_mime = (content_type or "").split(";")[0].strip().lower()
        clean_filename = (filename or "audio.wav").strip() or "audio.wav"
        ext = ""
        if "." in clean_filename:
            ext = "." + clean_filename.rsplit(".", 1)[-1].lower()

        if clean_mime not in self.settings.allowed_audio_mime_types:
            raise ValidationAppError(
                message=f"Unsupported audio MIME type '{clean_mime or 'unknown'}'.",
                code="UNSUPPORTED_AUDIO_TYPE",
                details={"allowed_mime_types": self.settings.allowed_audio_mime_types},
            )

        if ext and ext not in _ALLOWED_EXTENSIONS:
            raise ValidationAppError(
                message=f"Unsupported audio file extension '{ext}'.",
                code="UNSUPPORTED_AUDIO_EXTENSION",
            )

        detected_duration = duration_seconds
        if content[:4] == b"RIFF" and content[8:12] == b"WAVE":
            try:
                with wave.open(io.BytesIO(content), "rb") as wav_file:
                    frames = wav_file.getnframes()
                    rate = wav_file.getframerate()
                    if rate > 0:
                        detected_duration = frames / float(rate)
            except wave.Error as exc:
                raise ValidationAppError(
                    message="Uploaded WAV file appears corrupted or invalid.",
                    code="INVALID_AUDIO_FILE",
                ) from exc

        if detected_duration is not None:
            if detected_duration <= 0:
                raise ValidationAppError(
                    message="Audio duration must be greater than zero.",
                    code="INVALID_AUDIO_DURATION",
                )
            if detected_duration > self.settings.max_audio_duration_seconds:
                raise BadRequestError(
                    message="Audio duration exceeds maximum allowed length.",
                    code="AUDIO_DURATION_EXCEEDED",
                    details={
                        "max_seconds": self.settings.max_audio_duration_seconds,
                        "duration_seconds": round(detected_duration, 2),
                    },
                )

        return AudioInput(
            content=content,
            filename=clean_filename,
            content_type=clean_mime,
            duration_seconds=detected_duration,
        )

    async def transcribe_audio(
        self,
        audio_input: AudioInput,
        language_hint: str | None = None,
    ) -> SpeechToTextResult:
        result = await self.provider.transcribe(audio_input, language_hint=language_hint)
        if not result.detected_language:
            result.detected_language = self.identify_language(
                result.transcript,
                language_hint=language_hint,
            )
        return result

    @staticmethod
    def identify_language(
        transcript: str,
        *,
        detected_language: str | None = None,
        language_hint: str | None = None,
    ) -> str:
        if _URDU_SCRIPT_RE.search(transcript):
            return "ur"

        tokens = {t.strip(".,?!؟،").casefold() for t in transcript.split()}
        if tokens & _ROMAN_URDU_HINTS:
            return "ur-Latn"

        if detected_language:
            return detected_language
        if language_hint:
            return language_hint
        return "en"
