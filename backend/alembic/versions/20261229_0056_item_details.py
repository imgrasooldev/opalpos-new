"""Modifiers, labels, more than one category, and how an item is priced and shown on the POS.

Revision ID: 0056
Revises: 0055
Create Date: 2026-12-29 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0056"
down_revision: str | None = "0055"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _own(table: str, *columns: sa.Column[object], parent: str, parent_column: str) -> None:
    op.create_table(
        table,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            parent_column, sa.Uuid(), sa.ForeignKey(f"{parent}.id", ondelete="CASCADE"), nullable=False
        ),
        *columns,
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("admin_temp_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(f"ix_{table}_{parent_column}", table, [parent_column])
    op.create_index(f"ix_{table}_admin_temp_until", table, ["admin_temp_until"])


def _link(table: str, column: str, other: str) -> None:
    op.create_table(
        table,
        sa.Column(
            "product_id", sa.Uuid(), sa.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column(column, sa.Uuid(), sa.ForeignKey(f"{other}.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_index(f"ix_{table}_{column}", table, [column])


def _flag(table: str, column: str, on: bool) -> None:
    default = sa.true() if on else sa.false()
    op.add_column(table, sa.Column(column, sa.Boolean(), server_default=default, nullable=False))


def upgrade() -> None:
    op.add_column("categories", sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False))
    op.add_column("products", sa.Column("alternate_name", sa.String(length=200), nullable=True))
    op.add_column("products", sa.Column("color", sa.String(length=7), nullable=True))
    _flag("products", "variable_price", False)
    _flag("products", "show_on_pos", True)
    _flag("products", "is_revenue", True)
    op.add_column("products", sa.Column("minimum_age", sa.Integer(), nullable=True))
    _flag("products", "auto_availability", False)
    _flag("product_variants", "available", True)
    _flag("product_variants", "age_restricted", False)
    op.add_column("product_variants", sa.Column("image", sa.Text(), nullable=True))
    op.add_column("product_variants", sa.Column("thumbnail", sa.Text(), nullable=True))
    op.add_column("sale_lines", sa.Column("modifiers", sa.JSON(), nullable=True))
    op.add_column("sale_lines", sa.Column("receipt_name", sa.String(length=200), nullable=True))
    _flag("sale_lines", "is_revenue", True)
    _own(
        "item_labels",
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("show_in_reports", sa.Boolean(), nullable=False),
        parent="businesses",
        parent_column="business_id",
    )
    _own(
        "saved_discounts",
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("value", sa.Numeric(12, 2), nullable=False),
        parent="businesses",
        parent_column="business_id",
    )
    _own(
        "modifier_groups",
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("min_required", sa.Integer(), nullable=False),
        sa.Column("max_allowed", sa.Integer(), nullable=True),
        sa.Column("show_by_default", sa.Boolean(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        parent="businesses",
        parent_column="business_id",
    )
    _own(
        "modifiers",
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("alternate_name", sa.String(length=80), nullable=True),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("available", sa.Boolean(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        parent="modifier_groups",
        parent_column="group_id",
    )
    _link("product_categories", "category_id", "categories")
    _link("product_labels", "label_id", "item_labels")
    _link("product_modifier_groups", "group_id", "modifier_groups")


def downgrade() -> None:
    for table in (
        "product_modifier_groups",
        "product_labels",
        "product_categories",
        "modifiers",
        "modifier_groups",
        "saved_discounts",
        "item_labels",
    ):
        op.drop_table(table)
    for column in ("is_revenue", "receipt_name", "modifiers"):
        op.drop_column("sale_lines", column)
    for column in ("thumbnail", "image", "age_restricted", "available"):
        op.drop_column("product_variants", column)
    for column in (
        "auto_availability",
        "minimum_age",
        "is_revenue",
        "show_on_pos",
        "variable_price",
        "color",
        "alternate_name",
    ):
        op.drop_column("products", column)
    op.drop_column("categories", "sort_order")
