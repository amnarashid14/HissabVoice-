"""SQLAlchemy models for immutable stock movements and idempotency records."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class StockMovement(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Immutable audit log of all inventory quantity changes."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            ondelete="CASCADE",
            name="fk_stock_movements_business_id_businesses",
        ),
        ForeignKeyConstraint(
            ["business_id", "sale_id"],
            ["sales.business_id", "sales.id"],
            ondelete="RESTRICT",
            name="fk_stock_movements_business_sale",
        ),
        ForeignKeyConstraint(
            ["business_id", "product_id"],
            ["products.business_id", "products.id"],
            ondelete="RESTRICT",
            name="fk_stock_movements_business_product",
        ),
        CheckConstraint(
            "movement_type IN ('stock_in', 'stock_out', 'stock_set', 'opening_balance')",
            name="valid_movement_type",
        ),
        CheckConstraint(
            "reason_code IS NULL OR reason_code IN "
            "('restock', 'sale', 'entry_mistake', 'household_use', 'spoiled', 'expired', "
            "'count_correction', 'other', 'opening_balance')",
            name="valid_stock_reason_code",
        ),
        CheckConstraint(
            "previous_stock >= 0 AND new_stock >= 0",
            name="non_negative_movement_balances",
        ),
        CheckConstraint(
            "(movement_type = 'stock_in' AND quantity_change > 0) "
            "OR (movement_type = 'stock_out' AND quantity_change < 0) "
            "OR (movement_type = 'opening_balance' AND quantity_change > 0) "
            "OR (movement_type = 'stock_set')",
            name="valid_quantity_change_sign",
        ),
        Index("ix_stock_movements_business_created", "business_id", "created_at"),
        Index(
            "ix_stock_movements_business_product_created",
            "business_id",
            "product_id",
            "created_at",
        ),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    voice_command_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("voice_commands.id", ondelete="SET NULL"),
        nullable=True,
    )
    sale_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    movement_type: Mapped[str] = mapped_column(String(30), nullable=False)
    quantity_change: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    previous_stock: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    new_stock: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reason_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    reason_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class IdempotencyRecord(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Idempotency ledger preventing duplicate stock-changing operations."""

    __tablename__ = "idempotency_records"
    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "idempotency_key",
            name="uq_idempotency_records_business_key",
        ),
        Index("ix_idempotency_records_expires_at", "expires_at"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
