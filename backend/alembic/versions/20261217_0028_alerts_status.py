"""Alerts (incidents found by the 5-minute checks) and daily status for the public status page

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "alerts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("key", sa.String(80), nullable=False, index=True),
        sa.Column("level", sa.String(10), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("detail", sa.String(1000)),
        sa.Column("public_title", sa.String(200)),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), index=True),
    )
    op.create_table(
        "status_days",
        sa.Column("component", sa.String(30), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("checks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ok", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("worst", sa.String(10), nullable=False, server_default="ok"),
        sa.Column("last_status", sa.String(10), nullable=False, server_default="ok"),
        sa.Column("last_detail", sa.String(300)),
        sa.Column("last_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_table("status_days")
    op.drop_table("alerts")
