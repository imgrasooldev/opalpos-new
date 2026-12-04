"""Subscription history for MRR and churn reports

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-08
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PAYING = ("active", "past_due")


def upgrade() -> None:
    events = op.create_table(
        "subscription_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("business_name", sa.String(150), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=True),
        sa.Column("plan_id", sa.Uuid(), nullable=True),
        sa.Column("mrr_before_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("mrr_after_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_subscription_events_business_id", "subscription_events", ["business_id"])
    op.create_index("ix_subscription_events_created_at", "subscription_events", ["created_at"])

    # One starting event per existing shop, as it is today, dated when it signed up.
    connection = op.get_bind()
    prices = dict(
        connection.execute(sa.text("SELECT id, price_monthly_cents FROM plans").columns(id=sa.Uuid())).all()
    )
    rows = []
    for business_id, name, status, plan_id, is_active, created_at in connection.execute(
        sa.text(
            "SELECT id, name, subscription_status, plan_id, is_active, created_at FROM businesses"
        ).columns(
            id=sa.Uuid(),
            plan_id=sa.Uuid(),
            is_active=sa.Boolean(),
            created_at=sa.DateTime(timezone=True),
        )
    ):
        mrr = prices.get(plan_id, 0) if is_active and status in PAYING and plan_id else 0
        kind = "trial_started" if status == "trialing" else ("new" if mrr else "changed")
        rows.append(
            {
                "id": uuid.uuid7(),
                "business_id": business_id,
                "business_name": name,
                "kind": kind,
                "status": status,
                "plan_id": plan_id,
                "mrr_before_cents": 0,
                "mrr_after_cents": mrr,
                "created_at": created_at or datetime.now(UTC),
            }
        )
    if rows:
        op.bulk_insert(events, rows)


def downgrade() -> None:
    op.drop_index("ix_subscription_events_created_at", table_name="subscription_events")
    op.drop_index("ix_subscription_events_business_id", table_name="subscription_events")
    op.drop_table("subscription_events")
