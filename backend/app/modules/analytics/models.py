"""Persist vendor dismissals so repeated restock analyses respect user choices."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class RestockDismissal(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "restock_dismissals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id"], ["businesses.id"], ondelete="CASCADE",
            name="fk_restock_dismissals_business",
        ),
        ForeignKeyConstraint(
            ["business_id", "product_id"], ["products.business_id", "products.id"],
            ondelete="CASCADE", name="fk_restock_dismissals_business_product",
        ),
        UniqueConstraint("business_id", "product_id", name="uq_restock_dismissals_product"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    dismissed_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
