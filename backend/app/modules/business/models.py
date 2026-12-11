"""SQLAlchemy models for vendor businesses and memberships."""

import uuid

from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Business(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Vendor business entity supporting arbitrary vendor categories."""

    __tablename__ = "businesses"
    __table_args__ = (
        CheckConstraint(
            "report_week_start IN ('monday', 'saturday')",
            name="valid_report_week_start",
        ),
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    business_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    country_code: Mapped[str | None] = mapped_column(CHAR(2), nullable=True)
    default_currency: Mapped[str | None] = mapped_column(CHAR(3), nullable=True)
    timezone: Mapped[str | None] = mapped_column(String(60), nullable=True)
    report_week_start: Mapped[str] = mapped_column(
        String(10), nullable=False, default="monday", server_default=text("'monday'")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    members: Mapped[list["BusinessMember"]] = relationship(
        back_populates="business",
        cascade="all, delete-orphan",
    )


class BusinessMember(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Associates users with businesses and assigns RBAC roles."""

    __tablename__ = "business_members"
    __table_args__ = (
        UniqueConstraint("business_id", "user_id", name="uq_business_members_business_user"),
        CheckConstraint(
            "role IN ('owner', 'manager', 'staff')",
            name="valid_business_role",
        ),
        Index("ix_business_members_user_id", "user_id"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(30), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    business: Mapped[Business] = relationship(back_populates="members")
    user = relationship("User")
