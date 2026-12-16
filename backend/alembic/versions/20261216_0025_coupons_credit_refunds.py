"""Coupons (promo codes), shop discounts, OpalPOS credit and refunds

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _stamps() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]


def upgrade() -> None:
    op.create_table(
        "coupons",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(30), nullable=False, unique=True),
        sa.Column("description", sa.String(200)),
        sa.Column("percent_off", sa.Integer()),
        sa.Column("amount_off_cents", sa.Integer()),
        sa.Column("duration_months", sa.Integer()),
        sa.Column("max_redemptions", sa.Integer()),
        sa.Column("times_redeemed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("redeem_by", sa.Date()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", sa.String(150), nullable=False),
        *_stamps(),
    )
    op.create_table(
        "shop_discounts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "business_id",
            sa.Uuid(),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("coupon_id", sa.Uuid(), sa.ForeignKey("coupons.id", ondelete="SET NULL")),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("percent_off", sa.Integer()),
        sa.Column("amount_off_cents", sa.Integer()),
        sa.Column("months_left", sa.Integer()),
        sa.Column("applied_by", sa.String(150), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        *_stamps(),
    )
    op.create_table(
        "credit_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "business_id",
            sa.Uuid(),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(200), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), sa.ForeignKey("invoices.id", ondelete="SET NULL")),
        sa.Column("created_by", sa.String(150), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )
    op.create_table(
        "refunds",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "payment_id",
            sa.Uuid(),
            sa.ForeignKey("payments.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("business_id", sa.Uuid(), sa.ForeignKey("businesses.id", ondelete="SET NULL"), index=True),
        sa.Column("business_name", sa.String(150), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(200), nullable=False),
        sa.Column("to_credit", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.String(150), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )
    op.add_column("invoices", sa.Column("discount_cents", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("invoices", sa.Column("discount_code", sa.String(30)))
    op.add_column("payments", sa.Column("refunded_cents", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("payments", "refunded_cents")
    op.drop_column("invoices", "discount_code")
    op.drop_column("invoices", "discount_cents")
    op.drop_table("refunds")
    op.drop_table("credit_entries")
    op.drop_table("shop_discounts")
    op.drop_table("coupons")
