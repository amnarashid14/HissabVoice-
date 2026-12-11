"""add recoverable zero-stock product archive timestamps

Revision ID: 4b9d2e8a6c13
Revises: e8043b1f92cd
Create Date: 2026-12-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4b9d2e8a6c13"
down_revision: str | Sequence[str] | None = "e8043b1f92cd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_products_archived_at",
        "products",
        ["archived_at"],
        postgresql_where=sa.text("archived_at IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_products_archived_at", table_name="products")
    op.drop_column("products", "archived_at")
