"""Inventory: expiry batches (lots), stock alert settings, default supplier per item and supplier codes

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "stock_lots",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=False),
        sa.Column("lot_code", sa.String(length=60), nullable=True),
        sa.Column("expires_on", sa.Date(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("admin_temp_until", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["branches.id"], name=op.f("fk_stock_lots_branch_id_branches"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_stock_lots_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["product_variants.id"],
            name=op.f("fk_stock_lots_variant_id_product_variants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_lots")),
    )
    op.create_index(op.f("ix_stock_lots_admin_temp_until"), "stock_lots", ["admin_temp_until"], unique=False)
    op.create_index(op.f("ix_stock_lots_branch_id"), "stock_lots", ["branch_id"], unique=False)
    op.create_index(op.f("ix_stock_lots_variant_id"), "stock_lots", ["variant_id"], unique=False)
    op.create_index(
        "ix_stock_lots_business_expiry", "stock_lots", ["business_id", "expires_on"], unique=False
    )
    with op.batch_alter_table("stock_transfer_lines") as batch:
        batch.add_column(sa.Column("lots", sa.JSON(), nullable=True))
    with op.batch_alter_table("businesses") as batch:
        batch.add_column(
            sa.Column("expiry_warn_days", sa.SmallInteger(), server_default="30", nullable=False)
        )
        batch.add_column(
            sa.Column("stock_alert_email", sa.Boolean(), server_default=sa.true(), nullable=False)
        )
    with op.batch_alter_table("products") as batch:
        batch.add_column(sa.Column("supplier_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            op.f("fk_products_supplier_id_suppliers"),
            "suppliers",
            ["supplier_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index(op.f("ix_products_supplier_id"), ["supplier_id"], unique=False)
    with op.batch_alter_table("product_variants") as batch:
        batch.add_column(sa.Column("supplier_code", sa.String(length=60), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("product_variants") as batch:
        batch.drop_column("supplier_code")
    with op.batch_alter_table("products") as batch:
        batch.drop_index(op.f("ix_products_supplier_id"))
        batch.drop_constraint(op.f("fk_products_supplier_id_suppliers"), type_="foreignkey")
        batch.drop_column("supplier_id")
    with op.batch_alter_table("businesses") as batch:
        batch.drop_column("stock_alert_email")
        batch.drop_column("expiry_warn_days")
    with op.batch_alter_table("stock_transfer_lines") as batch:
        batch.drop_column("lots")
    op.drop_index("ix_stock_lots_business_expiry", table_name="stock_lots")
    op.drop_index(op.f("ix_stock_lots_variant_id"), table_name="stock_lots")
    op.drop_index(op.f("ix_stock_lots_branch_id"), table_name="stock_lots")
    op.drop_index(op.f("ix_stock_lots_admin_temp_until"), table_name="stock_lots")
    op.drop_table("stock_lots")
