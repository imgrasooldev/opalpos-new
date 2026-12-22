"""The product library shops add products from: library_products, library_variants, products.library_id.

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-23 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "library_products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(80), nullable=True),
        sa.Column("brand", sa.String(80), nullable=True),
        sa.Column("unit", sa.String(40), nullable=True),
        sa.Column("image", sa.Text(), nullable=True),
        sa.Column("thumbnail", sa.Text(), nullable=True),
        sa.Column("option_names", sa.JSON(), nullable=False),
        sa.Column("age_restricted", sa.Boolean(), nullable=False),
        sa.Column("track_stock", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_library_products")),
    )
    for column in ("name", "category", "brand"):
        op.create_index(op.f(f"ix_library_products_{column}"), "library_products", [column])
    op.create_table(
        "library_variants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("option_values", sa.JSON(), nullable=False),
        sa.Column("sku", sa.String(40), nullable=True),
        sa.Column("barcode", sa.String(40), nullable=True),
        sa.Column("price", sa.Numeric(12, 2), nullable=True),
        sa.Column("volume_ml", sa.Numeric(8, 2), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["library_products.id"],
            name=op.f("fk_library_variants_product_id_library_products"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_library_variants")),
        sa.UniqueConstraint("barcode", name=op.f("uq_library_variants_barcode")),
    )
    op.create_index(op.f("ix_library_variants_product_id"), "library_variants", ["product_id"])
    with op.batch_alter_table("products") as batch:
        batch.add_column(sa.Column("library_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            batch.f("fk_products_library_id_library_products"),
            "library_products",
            ["library_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index(batch.f("ix_products_library_id"), ["library_id"])


def downgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.drop_index(batch.f("ix_products_library_id"))
        batch.drop_constraint(batch.f("fk_products_library_id_library_products"), type_="foreignkey")
        batch.drop_column("library_id")
    op.drop_table("library_variants")
    op.drop_table("library_products")
