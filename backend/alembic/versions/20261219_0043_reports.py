"""Reports permission: roles that see everyone's sales also get reports.

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-19 01:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0043"
down_revision: str | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _grant(add=True)


def downgrade() -> None:
    _grant(add=False)


def _grant(*, add: bool) -> None:
    roles = sa.table("business_roles", sa.column("id", sa.Uuid()), sa.column("permissions", sa.JSON()))
    bind = op.get_bind()
    for role_id, permissions in bind.execute(sa.select(roles.c.id, roles.c.permissions)).all():
        old = list(permissions or [])
        if add:
            new = old + ["reports.view"] if "sales.view" in old and "reports.view" not in old else old
        else:
            new = [p for p in old if p != "reports.view"]
        if new != old:
            bind.execute(roles.update().where(roles.c.id == role_id).values(permissions=new))
