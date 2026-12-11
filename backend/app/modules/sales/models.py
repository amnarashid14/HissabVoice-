"""SQLAlchemy models for explicit sales, FIFO allocations, and corrections."""

import uuid
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import CHAR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class Sale(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """A customer sale with sale-time price and product-name snapshots."""

    __tablename__ = "sales"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "product_id"],
            ["products.business_id", "products.id"],
            ondelete="RESTRICT",
            name="fk_sales_business_product",
        ),
        UniqueConstraint("business_id", "id", name="uq_sales_business_id_id"),
        CheckConstraint("quantity >= 0", name="non_negative_quantity"),
        CheckConstraint("unit_price >= 0", name="non_negative_unit_price"),
        CheckConstraint("total_amount >= 0", name="non_negative_total_amount"),
        Index("ix_sales_business_created", "business_id", "created_at"),
        Index("ix_sales_business_product_created", "business_id", "product_id", "created_at"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    voice_command_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("voice_commands.id", ondelete="SET NULL"), nullable=True
    )
    product_name_ur: Mapped[str] = mapped_column(String(200), nullable=False)
    product_name_en: Mapped[str] = mapped_column(String(200), nullable=False)
    unit_code: Mapped[str] = mapped_column(String(30), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)

    cost_allocations: Mapped[list["SaleCostAllocation"]] = relationship(
        back_populates="sale",
        cascade="all, delete-orphan",
        order_by="SaleCostAllocation.created_at",
    )
    corrections: Mapped[list["SaleCorrection"]] = relationship(
        back_populates="sale",
        order_by="SaleCorrection.created_at",
    )


class SaleCostAllocation(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """FIFO allocation from a sale to one or more product cost versions."""

    __tablename__ = "sale_cost_allocations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "sale_id"],
            ["sales.business_id", "sales.id"],
            ondelete="CASCADE",
            name="fk_sale_cost_allocations_business_sale",
        ),
        ForeignKeyConstraint(
            ["business_id", "product_cost_version_id"],
            ["product_cost_versions.business_id", "product_cost_versions.id"],
            ondelete="RESTRICT",
            name="fk_sale_cost_allocations_business_cost_version",
        ),
        CheckConstraint("quantity > 0", name="positive_allocation_quantity"),
        CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="non_negative_allocated_cost"),
        CheckConstraint(
            "total_cost IS NULL OR total_cost >= 0",
            name="non_negative_allocation_total",
        ),
        Index("ix_sale_cost_allocations_sale", "business_id", "sale_id"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    sale_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_cost_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    total_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)

    sale: Mapped[Sale] = relationship(back_populates="cost_allocations")


class SaleCorrection(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Append-only history for owner corrections to a saved sale quantity."""

    __tablename__ = "sale_corrections"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "sale_id"],
            ["sales.business_id", "sales.id"],
            ondelete="RESTRICT",
            name="fk_sale_corrections_business_sale",
        ),
        CheckConstraint("previous_quantity > 0", name="positive_previous_sale_quantity"),
        CheckConstraint("corrected_quantity >= 0", name="non_negative_corrected_sale_quantity"),
        Index("ix_sale_corrections_business_sale_created", "business_id", "sale_id", "created_at"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    sale_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    voice_command_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("voice_commands.id", ondelete="SET NULL"), nullable=True
    )
    previous_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    corrected_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(30), nullable=False)
    reason_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    sale: Mapped[Sale] = relationship(back_populates="corrections")
