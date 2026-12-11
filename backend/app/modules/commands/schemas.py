"""Pydantic schemas for voice/text command orchestration endpoints."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.ai.schemas import ParsedCommand
from app.shared.enums import CommandStatus


class TextCommandRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    language_hint: str | None = Field(default=None, max_length=20)

    @field_validator("text")
    @classmethod
    def clean_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Command text cannot be empty.")
        return cleaned


class CommandConfirmRequest(BaseModel):
    confirmed: bool


class CommandClarifyRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=500)

    @field_validator("answer")
    @classmethod
    def clean_answer(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Clarification answer cannot be empty.")
        return cleaned


class CommandReviewRequest(BaseModel):
    """Vendor-edited transcript and/or structured interpretation before saving."""

    transcript: str | None = Field(default=None, min_length=1, max_length=1000)
    parsed: ParsedCommand | None = None

    @field_validator("transcript")
    @classmethod
    def clean_transcript(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Transcript cannot be empty.")
        return cleaned

    @model_validator(mode="after")
    def validate_review_content(self) -> "CommandReviewRequest":
        if self.transcript is None and self.parsed is None:
            raise ValueError("Provide an edited transcript or reviewed command fields.")
        return self


class CommandResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    user_id: uuid.UUID
    transcript: str | None
    language: str | None
    response_language: str
    intent: str | None
    parsed_payload: dict[str, Any] | None
    status: CommandStatus
    clarification_message: str | None
    error_code: str | None
    created_at: datetime
    updated_at: datetime


class CommandSelectRequest(BaseModel):
    candidate_id: uuid.UUID
