"""add explicit reviewed command state

Revision ID: 7f3c2a9d6e10
Revises: 5d2a7c9e41bf
Create Date: 2026-12-10

"""

from collections.abc import Sequence

from alembic import op

revision: str = "7f3c2a9d6e10"
down_revision: str | Sequence[str] | None = "5d2a7c9e41bf"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_STATUS_CHECK = (
    "status IN ('received', 'transcribed', 'parsed', 'needs_clarification', "
    "'awaiting_confirmation', 'awaiting_review', 'executed', 'failed', 'cancelled')"
)


def upgrade() -> None:
    op.drop_constraint(
        op.f("ck_voice_commands_valid_voice_command_status"),
        "voice_commands",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_voice_commands_valid_voice_command_status"),
        "voice_commands",
        _STATUS_CHECK,
    )


def downgrade() -> None:
    op.execute(
        "UPDATE voice_commands SET status = 'cancelled' WHERE status = 'awaiting_review'"
    )
    op.drop_constraint(
        op.f("ck_voice_commands_valid_voice_command_status"),
        "voice_commands",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_voice_commands_valid_voice_command_status"),
        "voice_commands",
        "status IN ('received', 'transcribed', 'parsed', 'needs_clarification', "
        "'awaiting_confirmation', 'executed', 'failed', 'cancelled')",
    )
