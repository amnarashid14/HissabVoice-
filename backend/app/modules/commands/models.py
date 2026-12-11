"""SQLAlchemy model for voice and text command processing lifecycle."""

import uuid
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class VoiceCommand(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Stores interpreted command payloads and state transitions without raw audio."""

    __tablename__ = "voice_commands"
    __table_args__ = (
        UniqueConstraint("business_id", "id", name="uq_voice_commands_business_id_id"),
        CheckConstraint(
            "status IN ('received', 'transcribed', 'parsed', 'needs_clarification', "
            "'awaiting_confirmation', 'awaiting_review', 'executed', 'failed', 'cancelled')",
            name="valid_voice_command_status",
        ),
        CheckConstraint(
            "response_language IN ('ur', 'en', 'ro')",
            name="valid_voice_command_response_language",
        ),
        Index("ix_voice_commands_business_created", "business_id", "created_at"),
        Index(
            "ix_voice_commands_business_user_created",
            "business_id",
            "user_id",
            "created_at",
        ),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str | None] = mapped_column(String(20), nullable=True)
    response_language: Mapped[str] = mapped_column(
        String(5), nullable=False, default="ur", server_default="ur"
    )
    intent: Mapped[str | None] = mapped_column(String(50), nullable=True)
    parsed_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    clarification_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
