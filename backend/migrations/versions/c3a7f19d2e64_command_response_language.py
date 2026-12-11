"""persist selected response language on voice/text commands

Revision ID: c3a7f19d2e64
Revises: 9b1e4c7d2f50
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3a7f19d2e64"
down_revision: str | Sequence[str] | None = "9b1e4c7d2f50"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "voice_commands",
        sa.Column("response_language", sa.String(length=5), server_default="ur", nullable=False),
    )
    op.create_check_constraint(
        "valid_voice_command_response_language",
        "voice_commands",
        "response_language IN ('ur', 'en', 'ro')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "valid_voice_command_response_language", "voice_commands", type_="check"
    )
    op.drop_column("voice_commands", "response_language")
