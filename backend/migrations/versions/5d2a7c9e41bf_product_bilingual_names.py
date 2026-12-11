"""add Urdu and English product labels

Revision ID: 5d2a7c9e41bf
Revises: 1a9c6f72d8b3
Create Date: 2026-12-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5d2a7c9e41bf"
down_revision: str | Sequence[str] | None = "1a9c6f72d8b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("products", sa.Column("name_ur", sa.String(length=200), nullable=True))
    op.add_column("products", sa.Column("name_en", sa.String(length=200), nullable=True))
    op.execute("UPDATE products SET name_ur = name, name_en = name")
    op.alter_column("products", "name_ur", nullable=False)
    op.alter_column("products", "name_en", nullable=False)


def downgrade() -> None:
    op.drop_column("products", "name_en")
    op.drop_column("products", "name_ur")
