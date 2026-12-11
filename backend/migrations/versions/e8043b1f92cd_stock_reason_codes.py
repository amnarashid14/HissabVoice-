"""constrain stock movement reason codes

Revision ID: e8043b1f92cd
Revises: 7f3c2a9d6e10
Create Date: 2026-12-10

"""

from collections.abc import Sequence

from alembic import op

revision: str = "e8043b1f92cd"
down_revision: str | Sequence[str] | None = "7f3c2a9d6e10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_stock_movements_valid_stock_reason_code",
        "stock_movements",
        "reason_code IS NULL OR reason_code IN "
        "('restock', 'sale', 'entry_mistake', 'household_use', 'spoiled', 'expired', "
        "'count_correction', 'other', 'opening_balance')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_stock_movements_valid_stock_reason_code",
        "stock_movements",
        type_="check",
    )
