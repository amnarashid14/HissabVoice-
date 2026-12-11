"""sales and FIFO cost ledger foundation

Revision ID: 1a9c6f72d8b3
Revises: f4a7fbb34b4c
Create Date: 2026-12-10

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "1a9c6f72d8b3"
down_revision: str | Sequence[str] | None = "f4a7fbb34b4c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "product_cost_versions",
        sa.Column("business_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 2), nullable=True),
        sa.Column("quantity_received", sa.Numeric(18, 3), nullable=False),
        sa.Column("quantity_remaining", sa.Numeric(18, 3), nullable=False),
        sa.Column("received_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("version_number > 0", name="ck_product_cost_versions_positive_version_number"),
        sa.CheckConstraint("quantity_received > 0", name="ck_product_cost_versions_positive_received_quantity"),
        sa.CheckConstraint("quantity_remaining >= 0", name="ck_product_cost_versions_non_negative_remaining_quantity"),
        sa.CheckConstraint("quantity_remaining <= quantity_received", name="ck_product_cost_versions_remaining_not_above_received"),
        sa.CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="ck_product_cost_versions_non_negative_unit_cost"),
        sa.ForeignKeyConstraint(
            ["business_id", "product_id"],
            ["products.business_id", "products.id"],
            name="fk_product_cost_versions_business_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["received_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("business_id", "id", name="uq_product_cost_versions_business_id_id"),
        sa.UniqueConstraint("product_id", "version_number", name="uq_product_cost_versions_product_version"),
    )
    op.create_index(
        "ix_product_cost_versions_business_product_fifo",
        "product_cost_versions",
        ["business_id", "product_id", "created_at"],
    )

    op.create_table(
        "sales",
        sa.Column("business_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("voice_command_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("product_name_ur", sa.String(200), nullable=False),
        sa.Column("product_name_en", sa.String(200), nullable=False),
        sa.Column("unit_code", sa.String(30), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 3), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("total_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("quantity >= 0", name="ck_sales_non_negative_quantity"),
        sa.CheckConstraint("unit_price >= 0", name="ck_sales_non_negative_unit_price"),
        sa.CheckConstraint("total_amount >= 0", name="ck_sales_non_negative_total_amount"),
        sa.ForeignKeyConstraint(
            ["business_id", "product_id"],
            ["products.business_id", "products.id"],
            name="fk_sales_business_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["voice_command_id"], ["voice_commands.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("business_id", "id", name="uq_sales_business_id_id"),
    )
    op.create_index("ix_sales_business_created", "sales", ["business_id", "created_at"])
    op.create_index("ix_sales_business_product_created", "sales", ["business_id", "product_id", "created_at"])

    op.create_table(
        "sale_cost_allocations",
        sa.Column("business_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sale_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_cost_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 3), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 2), nullable=True),
        sa.Column("total_cost", sa.Numeric(18, 2), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_sale_cost_allocations_positive_allocation_quantity"),
        sa.CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="ck_sale_cost_allocations_non_negative_allocated_cost"),
        sa.CheckConstraint("total_cost IS NULL OR total_cost >= 0", name="ck_sale_cost_allocations_non_negative_allocation_total"),
        sa.ForeignKeyConstraint(
            ["business_id", "sale_id"],
            ["sales.business_id", "sales.id"],
            name="fk_sale_cost_allocations_business_sale",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "product_cost_version_id"],
            ["product_cost_versions.business_id", "product_cost_versions.id"],
            name="fk_sale_cost_allocations_business_cost_version",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_sale_cost_allocations_sale", "sale_cost_allocations", ["business_id", "sale_id"])

    op.create_table(
        "sale_corrections",
        sa.Column("business_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sale_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("voice_command_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("previous_quantity", sa.Numeric(18, 3), nullable=False),
        sa.Column("corrected_quantity", sa.Numeric(18, 3), nullable=False),
        sa.Column("reason_code", sa.String(30), nullable=False),
        sa.Column("reason_note", sa.Text(), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("previous_quantity > 0", name="ck_sale_corrections_positive_previous_sale_quantity"),
        sa.CheckConstraint("corrected_quantity >= 0", name="ck_sale_corrections_non_negative_corrected_sale_quantity"),
        sa.ForeignKeyConstraint(
            ["business_id", "sale_id"],
            ["sales.business_id", "sales.id"],
            name="fk_sale_corrections_business_sale",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["voice_command_id"], ["voice_commands.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_sale_corrections_business_sale_created",
        "sale_corrections",
        ["business_id", "sale_id", "created_at"],
    )

    op.add_column("stock_movements", sa.Column("sale_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("stock_movements", sa.Column("reason_code", sa.String(30), nullable=True))
    op.add_column("stock_movements", sa.Column("reason_note", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_stock_movements_business_sale",
        "stock_movements",
        "sales",
        ["business_id", "sale_id"],
        ["business_id", "id"],
        ondelete="RESTRICT",
    )

    # Preserve current balances as one legacy cost layer per stocked product.
    bind = op.get_bind()
    legacy_rows = bind.execute(
        sa.text(
            "SELECT business_id, id AS product_id, CAST(NULL AS NUMERIC(18, 2)) AS unit_cost, "
            "current_stock AS quantity, created_at, updated_at "
            "FROM products WHERE current_stock > 0"
        )
    ).mappings()
    insert = sa.text(
        "INSERT INTO product_cost_versions "
        "(id, business_id, product_id, version_number, unit_cost, quantity_received, "
        "quantity_remaining, received_by, created_at, updated_at) "
        "VALUES (:id, :business_id, :product_id, 1, :unit_cost, :quantity, :quantity, "
        "NULL, :created_at, :updated_at)"
    )
    legacy_params = [
        {
            "id": uuid.uuid4(),
            "business_id": row["business_id"],
            "product_id": row["product_id"],
            "unit_cost": row["unit_cost"],
            "quantity": row["quantity"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        for row in legacy_rows
    ]
    # executemany with an empty parameter list fails on a fresh database.
    if legacy_params:
        bind.execute(insert, legacy_params)


def downgrade() -> None:
    op.drop_constraint("fk_stock_movements_business_sale", "stock_movements", type_="foreignkey")
    op.drop_column("stock_movements", "reason_note")
    op.drop_column("stock_movements", "reason_code")
    op.drop_column("stock_movements", "sale_id")
    op.drop_index("ix_sale_corrections_business_sale_created", table_name="sale_corrections")
    op.drop_table("sale_corrections")
    op.drop_index("ix_sale_cost_allocations_sale", table_name="sale_cost_allocations")
    op.drop_table("sale_cost_allocations")
    op.drop_index("ix_sales_business_product_created", table_name="sales")
    op.drop_index("ix_sales_business_created", table_name="sales")
    op.drop_table("sales")
    op.drop_index("ix_product_cost_versions_business_product_fifo", table_name="product_cost_versions")
    op.drop_table("product_cost_versions")
