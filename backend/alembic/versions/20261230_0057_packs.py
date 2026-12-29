"""Packs (a carton of 10) and more than one barcode for a variant; purchase order lines bought in packs.

Revision ID: 0057
Revises: 0056
Create Date: 2026-12-30 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0057"
down_revision: str | None = "0056"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "variant_packs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "business_id", sa.Uuid(), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "variant_id", sa.Uuid(), sa.ForeignKey("product_variants.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(length=40), nullable=True),
        sa.Column("units", sa.Integer(), server_default="1", nullable=False),
        sa.Column("barcode", sa.String(length=40), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("admin_temp_until", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("business_id", "barcode", name="uq_variant_packs_barcode"),
    )
    op.create_index("ix_variant_packs_variant_id", "variant_packs", ["variant_id"])
    op.create_index("ix_variant_packs_admin_temp_until", "variant_packs", ["admin_temp_until"])
    op.add_column("purchase_order_lines", sa.Column("pack_name", sa.String(length=40), nullable=True))
    op.add_column("purchase_order_lines", sa.Column("pack_units", sa.Integer(), nullable=True))
    op.add_column("purchase_order_lines", sa.Column("pack_cost", sa.Numeric(12, 2), nullable=True))


def downgrade() -> None:
    for column in ("pack_cost", "pack_units", "pack_name"):
        op.drop_column("purchase_order_lines", column)
    op.drop_table("variant_packs")
