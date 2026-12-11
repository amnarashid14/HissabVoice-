"""add weekly report snapshots and business report week start

Revision ID: 9b1e4c7d2f50
Revises: 6a2f8c1d9e43
Create Date: 2026-12-10

The ``ReportRun`` model and ``businesses.report_week_start`` column existed in the
ORM without a migration, so a freshly migrated database did not match the code.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "9b1e4c7d2f50"
down_revision: str | Sequence[str] | None = "6a2f8c1d9e43"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "businesses",
        sa.Column(
            "report_week_start",
            sa.String(length=10),
            nullable=False,
            server_default=sa.text("'monday'"),
        ),
    )
    op.create_check_constraint(
        "valid_report_week_start",
        "businesses",
        "report_week_start IN ('monday', 'saturday')",
    )
    op.create_table(
        "report_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("period_type", sa.String(length=10), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("week_start", sa.String(length=10), nullable=False),
        sa.Column("timezone", sa.String(length=60), nullable=False),
        sa.Column("report_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("period_type = 'weekly'", name="weekly_report_runs_only"),
        sa.CheckConstraint(
            "week_start IN ('monday', 'saturday')",
            name="valid_report_run_week_start",
        ),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "business_id",
            "period_type",
            "period_start",
            "week_start",
            name="uq_report_runs_business_period_week_start",
        ),
    )
    op.create_index(
        "ix_report_runs_business_period",
        "report_runs",
        ["business_id", "period_start"],
    )


def downgrade() -> None:
    op.drop_index("ix_report_runs_business_period", table_name="report_runs")
    op.drop_table("report_runs")
    op.drop_constraint("valid_report_week_start", "businesses", type_="check")
    op.drop_column("businesses", "report_week_start")
