"""Referral codes and referrals

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "referral_codes",
        sa.Column(
            "business_id",
            sa.Uuid(),
            sa.ForeignKey(
                "businesses.id", ondelete="CASCADE", name="fk_referral_codes_business_id_businesses"
            ),
            primary_key=True,
        ),
        sa.Column("code", sa.String(12), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "referrals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "referrer_id",
            sa.Uuid(),
            sa.ForeignKey("businesses.id", ondelete="CASCADE", name="fk_referrals_referrer_id_businesses"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "referred_id",
            sa.Uuid(),
            sa.ForeignKey("businesses.id", ondelete="CASCADE", name="fk_referrals_referred_id_businesses"),
            nullable=False,
            unique=True,
        ),
        sa.Column("code", sa.String(12), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("reward_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rewarded_at", sa.DateTime(timezone=True)),
        sa.Column("note", sa.String(200)),
    )


def downgrade() -> None:
    op.drop_table("referrals")
    op.drop_table("referral_codes")
