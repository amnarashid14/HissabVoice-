"""Pydantic schemas for voice/text command orchestration endpoints."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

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


class CommandResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    user_id: uuid.UUID
    transcript: str | None
    language: str | None
    intent: str | None
    parsed_payload: dict[str, Any] | None
    status: CommandStatus
    clarification_message: str | None
    error_code: str | None
    created_at: datetime
    updated_at: datetime
