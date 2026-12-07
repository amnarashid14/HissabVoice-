"""SQLAlchemy models for business-scoped products and voice matching aliases."""

import uuid
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Product(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Inventory product belonging strictly to one business."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("business_id", "id", name="uq_products_business_id_id"),
        Index(
            "uq_products_business_sku_not_null",
            "business_id",
            "sku",
            unique=True,
            postgresql_where=text("sku IS NOT NULL"),
        ),
        Index("ix_products_business_id", "business_id"),
        Index("ix_products_business_name", "business_id", "name"),
        Index("ix_products_business_normalized_name", "business_id", "normalized_name"),
        CheckConstraint("current_stock >= 0", name="non_negative_current_stock"),
        CheckConstraint(
            "low_stock_threshold IS NULL OR low_stock_threshold >= 0",
            name="non_negative_low_stock_threshold",
        ),
        CheckConstraint(
            "purchase_price IS NULL OR purchase_price >= 0",
            name="non_negative_purchase_price",
        ),
        CheckConstraint(
            "selling_price IS NULL OR selling_price >= 0",
            name="non_negative_selling_price",
        ),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    sku: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit_code: Mapped[str] = mapped_column(String(30), nullable=False)
    current_stock: Mapped[Decimal] = mapped_column(
        Numeric(18, 3),
        nullable=False,
        default=Decimal("0.000"),
    )
    low_stock_threshold: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    selling_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    aliases: Mapped[list["ProductAlias"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        overlaps="aliases",
    )


class ProductAlias(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Alternative product names (Urdu, Roman Urdu, English) for matching."""

    __tablename__ = "product_aliases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            ondelete="CASCADE",
            name="fk_product_aliases_business_id_businesses",
        ),
        ForeignKeyConstraint(
            ["business_id", "product_id"],
            ["products.business_id", "products.id"],
            ondelete="CASCADE",
            name="fk_product_aliases_business_product",
        ),
        UniqueConstraint(
            "business_id",
            "normalized_alias",
            name="uq_product_aliases_business_normalized_alias",
        ),
        Index("ix_product_aliases_product_id", "product_id"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    alias: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(200), nullable=False)
    language: Mapped[str | None] = mapped_column(String(20), nullable=True)

    product: Mapped[Product] = relationship(back_populates="aliases", overlaps="aliases")
