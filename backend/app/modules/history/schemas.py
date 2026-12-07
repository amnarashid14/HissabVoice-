"""Pydantic schemas for unified audit timeline history."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel


class HistoryEventResponse(BaseModel):
    event_type: Literal["stock_movement", "voice_command"]
    event_id: uuid.UUID
    occurred_at: datetime
    user_id: uuid.UUID
    summary: str
    details: dict[str, Any]
