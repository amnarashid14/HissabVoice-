"""HTTP routes for voice commands, text commands, clarification, confirmation, and history."""

import uuid

from fastapi import APIRouter, Depends, File, Form, Header, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_current_business_context,
    get_current_user,
    get_response_language,
)
from app.core.rate_limit import rate_limit_ai
from app.database.connection import get_db_session
from app.modules.auth.models import User
from app.modules.business.service import BusinessContext
from app.modules.commands.schemas import (
    CommandClarifyRequest,
    CommandConfirmRequest,
    CommandResponse,
    CommandReviewRequest,
    CommandSelectRequest,
    TextCommandRequest,
)
from app.modules.commands.service import CommandOrchestrationService
from app.shared.enums import CommandStatus
from app.shared.schemas import PaginatedResponse

router = APIRouter(tags=["commands"])


@router.post(
    "/voice/commands",
    response_model=CommandResponse,
    dependencies=[Depends(rate_limit_ai)],
    summary="Submit a spoken audio command for synchronous STT, parsing, and orchestration",
)
async def submit_voice_command(
    audio: UploadFile = File(...),
    language_hint: str | None = Form(default=None),
    response_language: str = Depends(get_response_language),
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    audio_bytes = await audio.read()
    service = CommandOrchestrationService(session)
    return await service.process_voice_command(
        context=context,
        user_id=current_user.id,
        audio_bytes=audio_bytes,
        filename=audio.filename,
        content_type=audio.content_type,
        language_hint=language_hint,
        response_language=response_language,
    )


@router.post(
    "/commands/text",
    response_model=CommandResponse,
    dependencies=[Depends(rate_limit_ai)],
    summary="Submit a text command (Urdu, Roman Urdu, English) for orchestration",
)
async def submit_text_command(
    payload: TextCommandRequest,
    response_language: str = Depends(get_response_language),
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    service = CommandOrchestrationService(session)
    return await service.process_text_command(
        context=context,
        user_id=current_user.id,
        text=payload.text,
        language_hint=payload.language_hint,
        response_language=response_language,
    )


@router.get(
    "/commands/history",
    response_model=PaginatedResponse[CommandResponse],
    summary="List voice and text command processing history for the current business",
)
async def get_command_history(
    status: CommandStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedResponse[CommandResponse]:
    service = CommandOrchestrationService(session)
    return await service.get_command_history(
        business_id=context.business.id,
        status=status,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/commands/{command_id}",
    response_model=CommandResponse,
    summary="Get the current state and details of a command",
)
async def get_command(
    command_id: uuid.UUID,
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    service = CommandOrchestrationService(session)
    return await service.get_command_status(
        business_id=context.business.id,
        command_id=command_id,
    )


@router.post(
    "/commands/{command_id}/clarify",
    response_model=CommandResponse,
    dependencies=[Depends(rate_limit_ai)],
    summary="Provide clarification for an ambiguous or incomplete command",
)
async def clarify_command(
    command_id: uuid.UUID,
    payload: CommandClarifyRequest,
    response_language: str = Depends(get_response_language),
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    service = CommandOrchestrationService(session)
    return await service.clarify_command(
        context=context,
        user_id=current_user.id,
        command_id=command_id,
        answer=payload.answer,
        response_language=response_language,
    )


@router.post(
    "/commands/{command_id}/select",
    response_model=CommandResponse,
    summary="Pick one of the offered product or sale candidates on screen",
)
async def select_command_candidate(
    command_id: uuid.UUID,
    payload: CommandSelectRequest,
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    return await CommandOrchestrationService(session).select_candidate(
        context=context,
        user_id=current_user.id,
        command_id=command_id,
        candidate_id=payload.candidate_id,
    )


@router.post(
    "/commands/{command_id}/confirm",
    response_model=CommandResponse,
    summary="Confirm or decline a pending command (e.g., unknown product creation)",
)
async def confirm_command(
    command_id: uuid.UUID,
    payload: CommandConfirmRequest,
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    service = CommandOrchestrationService(session)
    return await service.confirm_command(
        context=context,
        user_id=current_user.id,
        command_id=command_id,
        confirmed=payload.confirmed,
    )


@router.put(
    "/commands/{command_id}/review",
    response_model=CommandResponse,
    dependencies=[Depends(rate_limit_ai)],
    summary="Edit transcript or interpreted fields while reviewing or clarifying a command",
)
async def review_command(
    command_id: uuid.UUID,
    payload: CommandReviewRequest,
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    service = CommandOrchestrationService(session)
    return await service.review_command(
        context=context,
        user_id=current_user.id,
        command_id=command_id,
        transcript=payload.transcript,
        parsed=payload.parsed,
    )


@router.post(
    "/commands/{command_id}/save",
    response_model=CommandResponse,
    summary="Save and execute a vendor-reviewed command",
)
async def save_reviewed_command(
    command_id: uuid.UUID,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    service = CommandOrchestrationService(session)
    return await service.save_reviewed_command(
        context=context,
        user_id=current_user.id,
        command_id=command_id,
        idempotency_key=idempotency_key,
    )


@router.post(
    "/commands/{command_id}/cancel",
    response_model=CommandResponse,
    summary="Cancel a pending command",
)
async def cancel_command(
    command_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    service = CommandOrchestrationService(session)
    return await service.cancel_command(
        context=context,
        user_id=current_user.id,
        command_id=command_id,
    )
