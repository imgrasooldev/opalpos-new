"""Departments, home location and transfer history for staff

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _fk(table: str, column: str, ref: str, ondelete: str) -> sa.ForeignKey:
    return sa.ForeignKey(f"{ref}.id", ondelete=ondelete, name=f"fk_{table}_{column}_{ref}")


def upgrade() -> None:
    op.create_table(
        "departments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "business_id",
            sa.Uuid(),
            _fk("departments", "business_id", "businesses", "CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "branch_id", sa.Uuid(), _fk("departments", "branch_id", "branches", "CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column(
            "manager_id", sa.Uuid(), _fk("departments", "manager_id", "users", "SET NULL"), nullable=True
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("branch_id", "name", name="uq_departments_branch_id"),
    )
    op.create_index("ix_departments_business_id", "departments", ["business_id"])
    op.create_index("ix_departments_branch_id", "departments", ["branch_id"])

    op.create_table(
        "staff_moves",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "business_id",
            sa.Uuid(),
            _fk("staff_moves", "business_id", "businesses", "CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Uuid(), _fk("staff_moves", "user_id", "users", "CASCADE"), nullable=False),
        sa.Column(
            "from_branch_id",
            sa.Uuid(),
            _fk("staff_moves", "from_branch_id", "branches", "SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "from_department_id",
            sa.Uuid(),
            _fk("staff_moves", "from_department_id", "departments", "SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "to_branch_id",
            sa.Uuid(),
            _fk("staff_moves", "to_branch_id", "branches", "CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "to_department_id",
            sa.Uuid(),
            _fk("staff_moves", "to_department_id", "departments", "SET NULL"),
            nullable=True,
        ),
        sa.Column("effective_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="scheduled"),
        sa.Column("keep_access", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reason", sa.String(200), nullable=True),
        sa.Column("by_id", sa.Uuid(), _fk("staff_moves", "by_id", "users", "SET NULL"), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("held_reason", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_staff_moves_business_id", "staff_moves", ["business_id"])
    op.create_index("ix_staff_moves_user_id", "staff_moves", ["user_id"])
    op.create_index("ix_staff_moves_effective_on", "staff_moves", ["effective_on"])

    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("home_branch_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("department_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_users_home_branch_id_branches", "branches", ["home_branch_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_foreign_key(
            "fk_users_department_id_departments",
            "departments",
            ["department_id"],
            ["id"],
            ondelete="SET NULL",
        )
    with op.batch_alter_table("registers") as batch:
        batch.add_column(sa.Column("department_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_registers_department_id_departments",
            "departments",
            ["department_id"],
            ["id"],
            ondelete="SET NULL",
        )
    with op.batch_alter_table("time_entries") as batch:
        batch.add_column(sa.Column("department_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_time_entries_department_id_departments",
            "departments",
            ["department_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("time_entries") as batch:
        batch.drop_constraint("fk_time_entries_department_id_departments", type_="foreignkey")
        batch.drop_column("department_id")
    with op.batch_alter_table("registers") as batch:
        batch.drop_constraint("fk_registers_department_id_departments", type_="foreignkey")
        batch.drop_column("department_id")
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("fk_users_department_id_departments", type_="foreignkey")
        batch.drop_constraint("fk_users_home_branch_id_branches", type_="foreignkey")
        batch.drop_column("department_id")
        batch.drop_column("home_branch_id")
    op.drop_table("staff_moves")
    op.drop_table("departments")
