"""Saved weekly report snapshots for fast on-demand vendor review."""

import uuid
from datetime import date
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class ReportRun(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "report_runs"
    __table_args__ = (
        CheckConstraint("period_type = 'weekly'", name="weekly_report_runs_only"),
        CheckConstraint(
            "week_start IN ('monday', 'saturday')",
            name="valid_report_run_week_start",
        ),
        UniqueConstraint(
            "business_id",
            "period_type",
            "period_start",
            "week_start",
            name="uq_report_runs_business_period_week_start",
        ),
        Index("ix_report_runs_business_period", "business_id", "period_start"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    period_type: Mapped[str] = mapped_column(String(10), nullable=False, default="weekly")
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    week_start: Mapped[str] = mapped_column(String(10), nullable=False)
    timezone: Mapped[str] = mapped_column(String(60), nullable=False)
    report_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
