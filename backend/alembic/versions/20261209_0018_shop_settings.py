"""Shop settings: business profile, location address and hours, tax rates, settings sections

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BUSINESS_COLUMNS = [
    sa.Column("legal_name", sa.String(150), nullable=True),
    sa.Column("website", sa.String(255), nullable=True),
    sa.Column("tax_id", sa.String(20), nullable=True),
    sa.Column("address_line1", sa.String(200), nullable=True),
    sa.Column("address_line2", sa.String(200), nullable=True),
    sa.Column("city", sa.String(100), nullable=True),
    sa.Column("state", sa.String(2), nullable=True),
    sa.Column("postal_code", sa.String(10), nullable=True),
    sa.Column("country", sa.String(2), server_default="US", nullable=False),
    sa.Column("logo", sa.Text(), nullable=True),
    sa.Column("date_format", sa.String(10), server_default="MM/DD/YYYY", nullable=False),
    sa.Column("time_format", sa.String(3), server_default="12h", nullable=False),
    sa.Column("fiscal_year_start", sa.SmallInteger(), server_default="1", nullable=False),
    sa.Column("week_start", sa.String(6), server_default="sunday", nullable=False),
]
BRANCH_COLUMNS = [
    sa.Column("address_line2", sa.String(200), nullable=True),
    sa.Column("city", sa.String(100), nullable=True),
    sa.Column("state", sa.String(2), nullable=True),
    sa.Column("postal_code", sa.String(10), nullable=True),
    sa.Column("phone", sa.String(30), nullable=True),
    sa.Column("hours", sa.JSON(), nullable=True),
]


def upgrade() -> None:
    with op.batch_alter_table("businesses") as batch:
        for column in BUSINESS_COLUMNS:
            batch.add_column(column)
    with op.batch_alter_table("branches") as batch:
        for column in BRANCH_COLUMNS:
            batch.add_column(column)

    op.create_table(
        "shop_settings",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("receipt", sa.JSON(), nullable=False),
        sa.Column("numbering", sa.JSON(), nullable=False),
        sa.Column("payments", sa.JSON(), nullable=False),
        sa.Column("age_check", sa.JSON(), nullable=False),
        sa.Column("notifications", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name="fk_shop_settings_business_id_businesses",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("business_id", name="pk_shop_settings"),
    )
    op.create_table(
        "tax_rates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("rate_type", sa.String(10), nullable=False),
        sa.Column("rate", sa.Numeric(10, 4), nullable=False),
        sa.Column("included_in_price", sa.Boolean(), nullable=False),
        sa.Column("all_locations", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("admin_temp_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["business_id"], ["businesses.id"], name="fk_tax_rates_business_id_businesses", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tax_rates"),
    )
    op.create_index("ix_tax_rates_business_id", "tax_rates", ["business_id"])
    op.create_index("ix_tax_rates_admin_temp_until", "tax_rates", ["admin_temp_until"])
    op.create_table(
        "tax_rate_branches",
        sa.Column("tax_rate_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tax_rate_id"],
            ["tax_rates.id"],
            name="fk_tax_rate_branches_tax_rate_id_tax_rates",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["branches.id"], name="fk_tax_rate_branches_branch_id_branches", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("tax_rate_id", "branch_id", name="pk_tax_rate_branches"),
    )


def downgrade() -> None:
    op.drop_table("tax_rate_branches")
    op.drop_index("ix_tax_rates_admin_temp_until", table_name="tax_rates")
    op.drop_index("ix_tax_rates_business_id", table_name="tax_rates")
    op.drop_table("tax_rates")
    op.drop_table("shop_settings")
    with op.batch_alter_table("branches") as batch:
        for column in reversed(BRANCH_COLUMNS):
            batch.drop_column(column.name)
    with op.batch_alter_table("businesses") as batch:
        for column in reversed(BUSINESS_COLUMNS):
            batch.drop_column(column.name)
