"""Jobs and hourly pay; each shift keeps its job and rate

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "business_id",
            sa.Uuid(),
            sa.ForeignKey("businesses.id", ondelete="CASCADE", name="fk_jobs_business_id_businesses"),
            nullable=False,
        ),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("hourly_rate", sa.Numeric(10, 2), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("business_id", "name", name="uq_jobs_business_id"),
    )
    op.create_index("ix_jobs_business_id", "jobs", ["business_id"])
    op.create_table(
        "user_jobs",
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_user_jobs_user_id_users"),
            primary_key=True,
        ),
        sa.Column(
            "job_id",
            sa.Uuid(),
            sa.ForeignKey("jobs.id", ondelete="CASCADE", name="fk_user_jobs_job_id_jobs"),
            primary_key=True,
        ),
        sa.Column("hourly_rate", sa.Numeric(10, 2), nullable=True),
    )
    op.create_index("ix_user_jobs_job_id", "user_jobs", ["job_id"])
    with op.batch_alter_table("time_entries") as batch:
        batch.add_column(sa.Column("job_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("hourly_rate", sa.Numeric(12, 2), nullable=True))
        batch.create_foreign_key(
            "fk_time_entries_job_id_jobs", "jobs", ["job_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("time_entries") as batch:
        batch.drop_constraint("fk_time_entries_job_id_jobs", type_="foreignkey")
        batch.drop_column("hourly_rate")
        batch.drop_column("job_id")
    op.drop_table("user_jobs")
    op.drop_table("jobs")
