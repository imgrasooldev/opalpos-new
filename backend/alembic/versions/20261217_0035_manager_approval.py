"""Manager approval: which register actions need a manager's PIN, and who approved

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-17
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("shop_settings") as batch:
        batch.add_column(sa.Column("approvals", sa.JSON(), nullable=True))
    with op.batch_alter_table("drawer_events") as batch:
        batch.add_column(sa.Column("approved_by_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_drawer_events_approved_by_id_users", "users", ["approved_by_id"], ["id"], ondelete="SET NULL"
        )
    with op.batch_alter_table("drawer_sessions") as batch:
        batch.add_column(sa.Column("close_approved_by_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_drawer_sessions_close_approved_by_id_users",
            "users",
            ["close_approved_by_id"],
            ["id"],
            ondelete="SET NULL",
        )
    # Shops' own "Manager" roles (password log-in) may approve, as new shops' Manager role does.
    roles = sa.table(
        "business_roles",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String()),
        sa.column("permissions", sa.JSON()),
        sa.column("pin_login", sa.Boolean()),
    )
    bind = op.get_bind()
    for row in bind.execute(sa.select(roles.c.id, roles.c.permissions).where(roles.c.name == "Manager")):
        permissions = (
            row.permissions if isinstance(row.permissions, list) else json.loads(row.permissions or "[]")
        )
        if "drawer.use" in permissions and "approvals.give" not in permissions:
            bind.execute(
                roles.update()
                .where(roles.c.id == row.id)
                .values(permissions=[*permissions, "approvals.give"])
            )


def downgrade() -> None:
    with op.batch_alter_table("drawer_sessions") as batch:
        batch.drop_constraint("fk_drawer_sessions_close_approved_by_id_users", type_="foreignkey")
        batch.drop_column("close_approved_by_id")
    with op.batch_alter_table("drawer_events") as batch:
        batch.drop_constraint("fk_drawer_events_approved_by_id_users", type_="foreignkey")
        batch.drop_column("approved_by_id")
    with op.batch_alter_table("shop_settings") as batch:
        batch.drop_column("approvals")
