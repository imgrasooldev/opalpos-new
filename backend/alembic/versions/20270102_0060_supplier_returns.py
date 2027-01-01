"""Stock sent back to suppliers, and the credit they owe.

Revision ID: 0060
Revises: 0059
Create Date: 2027-01-02 01:21:54.006475
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0060"
down_revision: str | None = "0059"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "supplier_returns",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("reference", sa.String(length=60), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("sent_by", sa.Uuid(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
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
            ["branch_id"],
            ["branches.id"],
            name=op.f("fk_supplier_returns_branch_id_branches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_supplier_returns_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_supplier_returns_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["purchase_orders.id"],
            name=op.f("fk_supplier_returns_order_id_purchase_orders"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["sent_by"], ["users.id"], name=op.f("fk_supplier_returns_sent_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name=op.f("fk_supplier_returns_supplier_id_suppliers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_returns")),
        sa.UniqueConstraint("business_id", "number", name=op.f("uq_supplier_returns_business_id")),
    )
    op.create_index(
        op.f("ix_supplier_returns_admin_temp_until"), "supplier_returns", ["admin_temp_until"], unique=False
    )
    op.create_index(
        op.f("ix_supplier_returns_business_id"), "supplier_returns", ["business_id"], unique=False
    )
    op.create_index(op.f("ix_supplier_returns_order_id"), "supplier_returns", ["order_id"], unique=False)
    op.create_index(
        op.f("ix_supplier_returns_supplier_id"), "supplier_returns", ["supplier_id"], unique=False
    )
    op.create_table(
        "supplier_credits",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("return_id", sa.Uuid(), nullable=True),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("reference", sa.String(length=60), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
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
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_supplier_credits_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_supplier_credits_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["purchase_orders.id"],
            name=op.f("fk_supplier_credits_order_id_purchase_orders"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["return_id"],
            ["supplier_returns.id"],
            name=op.f("fk_supplier_credits_return_id_supplier_returns"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name=op.f("fk_supplier_credits_supplier_id_suppliers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_credits")),
        sa.UniqueConstraint("return_id", name=op.f("uq_supplier_credits_return_id")),
    )
    op.create_index(
        op.f("ix_supplier_credits_admin_temp_until"), "supplier_credits", ["admin_temp_until"], unique=False
    )
    op.create_index(
        op.f("ix_supplier_credits_business_id"), "supplier_credits", ["business_id"], unique=False
    )
    op.create_index(op.f("ix_supplier_credits_order_id"), "supplier_credits", ["order_id"], unique=False)
    op.create_index(
        op.f("ix_supplier_credits_supplier_id"), "supplier_credits", ["supplier_id"], unique=False
    )
    op.create_table(
        "supplier_return_lines",
        sa.Column("return_id", sa.Uuid(), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("reason", sa.String(length=12), nullable=False),
        sa.Column("lots", sa.JSON(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("admin_temp_until", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["return_id"],
            ["supplier_returns.id"],
            name=op.f("fk_supplier_return_lines_return_id_supplier_returns"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["product_variants.id"],
            name=op.f("fk_supplier_return_lines_variant_id_product_variants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_return_lines")),
        sa.UniqueConstraint("return_id", "variant_id", name=op.f("uq_supplier_return_lines_return_id")),
    )
    op.create_index(
        op.f("ix_supplier_return_lines_admin_temp_until"),
        "supplier_return_lines",
        ["admin_temp_until"],
        unique=False,
    )
    op.create_index(
        op.f("ix_supplier_return_lines_return_id"), "supplier_return_lines", ["return_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_supplier_return_lines_return_id"), table_name="supplier_return_lines")
    op.drop_index(op.f("ix_supplier_return_lines_admin_temp_until"), table_name="supplier_return_lines")
    op.drop_table("supplier_return_lines")
    op.drop_index(op.f("ix_supplier_credits_supplier_id"), table_name="supplier_credits")
    op.drop_index(op.f("ix_supplier_credits_order_id"), table_name="supplier_credits")
    op.drop_index(op.f("ix_supplier_credits_business_id"), table_name="supplier_credits")
    op.drop_index(op.f("ix_supplier_credits_admin_temp_until"), table_name="supplier_credits")
    op.drop_table("supplier_credits")
    op.drop_index(op.f("ix_supplier_returns_supplier_id"), table_name="supplier_returns")
    op.drop_index(op.f("ix_supplier_returns_order_id"), table_name="supplier_returns")
    op.drop_index(op.f("ix_supplier_returns_business_id"), table_name="supplier_returns")
    op.drop_index(op.f("ix_supplier_returns_admin_temp_until"), table_name="supplier_returns")
    op.drop_table("supplier_returns")
