"""Text-to-speech endpoints for spoken vendor replies."""

import uuid

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_business_context
from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.rate_limit import rate_limit_ai
from app.database.connection import get_db_session
from app.modules.business.service import BusinessContext
from app.modules.commands.repository import CommandRepository
from app.modules.voice.service import SpeechToTextService
from app.modules.voice.tts import build_tts_provider

router = APIRouter(tags=["voice"])


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class TranscriptionResponse(BaseModel):
    transcript: str
    detected_language: str | None = None


async def _speak(text: str) -> Response:
    limit = get_settings().tts_max_characters
    if len(text) > limit:
        raise ValidationAppError(
            message=f"Text is too long to speak (max {limit} characters).",
            code="TTS_TEXT_TOO_LONG",
        )
    audio = await build_tts_provider().synthesize(text.strip())
    return Response(
        content=audio.content,
        media_type=audio.content_type,
        headers={"X-TTS-Provider": audio.provider_name, "Cache-Control": "no-store"},
    )


@router.post(
    "/voice/speech",
    dependencies=[Depends(rate_limit_ai)],
    response_class=Response,
    summary="Convert text (usually an Urdu reply) to speech audio",
)
async def synthesize_speech(
    payload: SpeechRequest,
    _context: BusinessContext = Depends(get_current_business_context),
) -> Response:
    return await _speak(payload.text)


@router.post(
    "/voice/transcribe",
    response_model=TranscriptionResponse,
    dependencies=[Depends(rate_limit_ai)],
    summary="Transcribe a spoken clarification without creating a command",
)
async def transcribe_voice(
    audio: UploadFile = File(...),
    language_hint: str | None = Form(default="ur"),
    _context: BusinessContext = Depends(get_current_business_context),
) -> TranscriptionResponse:
    service = SpeechToTextService()
    audio_input = service.validate_audio(
        content=await audio.read(),
        filename=audio.filename,
        content_type=audio.content_type,
    )
    result = await service.transcribe_audio(audio_input, language_hint=language_hint)
    return TranscriptionResponse(
        transcript=result.transcript,
        detected_language=result.detected_language,
    )


@router.get(
    "/commands/{command_id}/speech",
    dependencies=[Depends(rate_limit_ai)],
    response_class=Response,
    summary="Speak the agent's Urdu reply for a command",
)
async def command_reply_speech(
    command_id: uuid.UUID,
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    command = await CommandRepository(session).get_by_id(
        business_id=context.business.id, command_id=command_id
    )
    if command is None:
        raise NotFoundError(message="Command not found.", code="COMMAND_NOT_FOUND")
    agent = (command.parsed_payload or {}).get("agent") or {}
    text = agent.get("reply_ur") or command.clarification_message
    if not text:
        raise NotFoundError(message="This command has no reply to speak.", code="NO_REPLY")
    return await _speak(str(text))
