"""Plans and free trial: plans table, business plan / subscription status / trial end

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-06

Businesses that already exist stay "active" with no plan (no limits). Default plans are made by the
app the first time they are needed (app.modules.billing.service.ensure_default_plans).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("description", sa.String(255), nullable=True),
        sa.Column("price_monthly_cents", sa.Integer(), nullable=False),
        sa.Column("max_branches", sa.Integer(), nullable=True),
        sa.Column("max_users", sa.Integer(), nullable=True),
        sa.Column("max_products", sa.Integer(), nullable=True),
        sa.Column("is_public", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plans")),
        sa.UniqueConstraint("code", name=op.f("uq_plans_code")),
    )
    with op.batch_alter_table("businesses") as batch:
        batch.add_column(sa.Column("plan_id", sa.Uuid(), nullable=True))
        batch.add_column(
            sa.Column("subscription_status", sa.String(20), server_default="active", nullable=False)
        )
        batch.add_column(sa.Column("trial_ends_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_index(op.f("ix_businesses_plan_id"), ["plan_id"])
        batch.create_foreign_key(
            op.f("fk_businesses_plan_id_plans"), "plans", ["plan_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("businesses") as batch:
        batch.drop_constraint(op.f("fk_businesses_plan_id_plans"), type_="foreignkey")
        batch.drop_index(op.f("ix_businesses_plan_id"))
        batch.drop_column("trial_ends_at")
        batch.drop_column("subscription_status")
        batch.drop_column("plan_id")
    op.drop_table("plans")
