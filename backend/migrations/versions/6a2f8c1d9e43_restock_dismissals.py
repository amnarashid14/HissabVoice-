"""persist vendor restock suggestion dismissals

Revision ID: 6a2f8c1d9e43
Revises: 4b9d2e8a6c13
Create Date: 2026-12-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "6a2f8c1d9e43"
down_revision: str | Sequence[str] | None = "4b9d2e8a6c13"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "restock_dismissals",
        sa.Column("business_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dismissed_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["business_id"], ["businesses.id"], ondelete="CASCADE",
            name="fk_restock_dismissals_business",
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "product_id"], ["products.business_id", "products.id"],
            ondelete="CASCADE", name="fk_restock_dismissals_business_product",
        ),
        sa.UniqueConstraint(
            "business_id", "product_id", name="uq_restock_dismissals_product"
        ),
    )


def downgrade() -> None:
    op.drop_table("restock_dismissals")
