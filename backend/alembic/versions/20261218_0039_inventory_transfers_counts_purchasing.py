"""Inventory: transfers between locations, stock counts, per-location reorder and shelf spot;
suppliers and purchase orders

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _give_purchasing() -> None:
    """Roles that may already change stock (inventory.edit) also get suppliers & purchase orders."""
    roles = sa.table("business_roles", sa.column("id", sa.Uuid()), sa.column("permissions", sa.JSON()))
    bind = op.get_bind()
    for role_id, permissions in bind.execute(sa.select(roles.c.id, roles.c.permissions)).all():
        perms = list(permissions or [])
        if "inventory.edit" in perms and "purchases.edit" not in perms:
            perms += [p for p in ("purchases.view", "purchases.edit") if p not in perms]
            bind.execute(roles.update().where(roles.c.id == role_id).values(permissions=perms))


def upgrade() -> None:
    op.create_table(
        "suppliers",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("contact_name", sa.String(length=120), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("address", sa.String(length=500), nullable=True),
        sa.Column("account_number", sa.String(length=60), nullable=True),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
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
            name=op.f("fk_suppliers_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_suppliers")),
    )
    op.create_index(op.f("ix_suppliers_admin_temp_until"), "suppliers", ["admin_temp_until"], unique=False)
    op.create_index(op.f("ix_suppliers_business_id"), "suppliers", ["business_id"], unique=False)
    op.create_table(
        "purchase_orders",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("expected_on", sa.Date(), nullable=True),
        sa.Column("reference", sa.String(length=60), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("shipping", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("ordered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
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
            name=op.f("fk_purchase_orders_branch_id_branches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_purchase_orders_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_purchase_orders_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name=op.f("fk_purchase_orders_supplier_id_suppliers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_orders")),
        sa.UniqueConstraint("business_id", "number", name=op.f("uq_purchase_orders_business_id")),
    )
    op.create_index(
        op.f("ix_purchase_orders_admin_temp_until"), "purchase_orders", ["admin_temp_until"], unique=False
    )
    op.create_index(op.f("ix_purchase_orders_business_id"), "purchase_orders", ["business_id"], unique=False)
    op.create_index(op.f("ix_purchase_orders_supplier_id"), "purchase_orders", ["supplier_id"], unique=False)
    op.create_table(
        "stock_counts",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("finished_by", sa.Uuid(), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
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
            name=op.f("fk_stock_counts_branch_id_branches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_stock_counts_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_stock_counts_created_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["finished_by"], ["users.id"], name=op.f("fk_stock_counts_finished_by_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_counts")),
        sa.UniqueConstraint("business_id", "number", name=op.f("uq_stock_counts_business_id")),
    )
    op.create_index(
        op.f("ix_stock_counts_admin_temp_until"), "stock_counts", ["admin_temp_until"], unique=False
    )
    op.create_index(op.f("ix_stock_counts_business_id"), "stock_counts", ["business_id"], unique=False)
    op.create_table(
        "stock_transfers",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("from_branch_id", sa.Uuid(), nullable=False),
        sa.Column("to_branch_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("sent_by", sa.Uuid(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_by", sa.Uuid(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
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
            name=op.f("fk_stock_transfers_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_stock_transfers_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["from_branch_id"],
            ["branches.id"],
            name=op.f("fk_stock_transfers_from_branch_id_branches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["received_by"],
            ["users.id"],
            name=op.f("fk_stock_transfers_received_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["sent_by"], ["users.id"], name=op.f("fk_stock_transfers_sent_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["to_branch_id"],
            ["branches.id"],
            name=op.f("fk_stock_transfers_to_branch_id_branches"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_transfers")),
        sa.UniqueConstraint("business_id", "number", name=op.f("uq_stock_transfers_business_id")),
    )
    op.create_index(
        op.f("ix_stock_transfers_admin_temp_until"), "stock_transfers", ["admin_temp_until"], unique=False
    )
    op.create_index(op.f("ix_stock_transfers_business_id"), "stock_transfers", ["business_id"], unique=False)
    op.create_table(
        "purchase_order_lines",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("received_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("admin_temp_until", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["purchase_orders.id"],
            name=op.f("fk_purchase_order_lines_order_id_purchase_orders"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["product_variants.id"],
            name=op.f("fk_purchase_order_lines_variant_id_product_variants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_order_lines")),
        sa.UniqueConstraint("order_id", "variant_id", name=op.f("uq_purchase_order_lines_order_id")),
    )
    op.create_index(
        op.f("ix_purchase_order_lines_admin_temp_until"),
        "purchase_order_lines",
        ["admin_temp_until"],
        unique=False,
    )
    op.create_index(
        op.f("ix_purchase_order_lines_order_id"), "purchase_order_lines", ["order_id"], unique=False
    )
    op.create_table(
        "stock_count_lines",
        sa.Column("count_id", sa.Uuid(), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=False),
        sa.Column("counted", sa.Numeric(precision=12, scale=3), nullable=True),
        sa.Column("expected", sa.Numeric(precision=12, scale=3), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("admin_temp_until", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["count_id"],
            ["stock_counts.id"],
            name=op.f("fk_stock_count_lines_count_id_stock_counts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["product_variants.id"],
            name=op.f("fk_stock_count_lines_variant_id_product_variants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_count_lines")),
        sa.UniqueConstraint("count_id", "variant_id", name=op.f("uq_stock_count_lines_count_id")),
    )
    op.create_index(
        op.f("ix_stock_count_lines_admin_temp_until"), "stock_count_lines", ["admin_temp_until"], unique=False
    )
    op.create_index(op.f("ix_stock_count_lines_count_id"), "stock_count_lines", ["count_id"], unique=False)
    op.create_table(
        "stock_transfer_lines",
        sa.Column("transfer_id", sa.Uuid(), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("received_quantity", sa.Numeric(precision=12, scale=3), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("admin_temp_until", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["transfer_id"],
            ["stock_transfers.id"],
            name=op.f("fk_stock_transfer_lines_transfer_id_stock_transfers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["product_variants.id"],
            name=op.f("fk_stock_transfer_lines_variant_id_product_variants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_transfer_lines")),
        sa.UniqueConstraint("transfer_id", "variant_id", name=op.f("uq_stock_transfer_lines_transfer_id")),
    )
    op.create_index(
        op.f("ix_stock_transfer_lines_admin_temp_until"),
        "stock_transfer_lines",
        ["admin_temp_until"],
        unique=False,
    )
    op.create_index(
        op.f("ix_stock_transfer_lines_transfer_id"), "stock_transfer_lines", ["transfer_id"], unique=False
    )
    with op.batch_alter_table("stock_levels") as batch:
        batch.add_column(sa.Column("reorder_point", sa.Numeric(precision=12, scale=3), nullable=True))
        batch.add_column(sa.Column("restock_to", sa.Numeric(precision=12, scale=3), nullable=True))
        batch.add_column(sa.Column("bin_location", sa.String(length=60), nullable=True))
    _give_purchasing()


def downgrade() -> None:
    with op.batch_alter_table("stock_levels") as batch:
        batch.drop_column("bin_location")
        batch.drop_column("restock_to")
        batch.drop_column("reorder_point")
    op.drop_index(op.f("ix_stock_transfer_lines_transfer_id"), table_name="stock_transfer_lines")
    op.drop_index(op.f("ix_stock_transfer_lines_admin_temp_until"), table_name="stock_transfer_lines")
    op.drop_table("stock_transfer_lines")
    op.drop_index(op.f("ix_stock_count_lines_count_id"), table_name="stock_count_lines")
    op.drop_index(op.f("ix_stock_count_lines_admin_temp_until"), table_name="stock_count_lines")
    op.drop_table("stock_count_lines")
    op.drop_index(op.f("ix_purchase_order_lines_order_id"), table_name="purchase_order_lines")
    op.drop_index(op.f("ix_purchase_order_lines_admin_temp_until"), table_name="purchase_order_lines")
    op.drop_table("purchase_order_lines")
    op.drop_index(op.f("ix_stock_transfers_business_id"), table_name="stock_transfers")
    op.drop_index(op.f("ix_stock_transfers_admin_temp_until"), table_name="stock_transfers")
    op.drop_table("stock_transfers")
    op.drop_index(op.f("ix_stock_counts_business_id"), table_name="stock_counts")
    op.drop_index(op.f("ix_stock_counts_admin_temp_until"), table_name="stock_counts")
    op.drop_table("stock_counts")
    op.drop_index(op.f("ix_purchase_orders_supplier_id"), table_name="purchase_orders")
    op.drop_index(op.f("ix_purchase_orders_business_id"), table_name="purchase_orders")
    op.drop_index(op.f("ix_purchase_orders_admin_temp_until"), table_name="purchase_orders")
    op.drop_table("purchase_orders")
    op.drop_index(op.f("ix_suppliers_business_id"), table_name="suppliers")
    op.drop_index(op.f("ix_suppliers_admin_temp_until"), table_name="suppliers")
    op.drop_table("suppliers")
