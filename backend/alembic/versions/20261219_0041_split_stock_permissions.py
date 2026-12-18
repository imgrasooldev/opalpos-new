"""Split inventory and purchasing permissions: adjust, transfer, count, expiry, levels, costs;
order, receive, suppliers. Roles keep what they could do before.

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SPLIT = {
    "inventory.edit": [
        "inventory.adjust",
        "inventory.transfer",
        "inventory.count",
        "inventory.expiry",
        "inventory.levels",
    ],
    "purchases.edit": ["purchases.order", "purchases.receive", "purchases.suppliers"],
}


def _rewrite(change: dict[str, list[str]]) -> None:
    roles = sa.table("business_roles", sa.column("id", sa.Uuid()), sa.column("permissions", sa.JSON()))
    bind = op.get_bind()
    for role_id, permissions in bind.execute(sa.select(roles.c.id, roles.c.permissions)).all():
        old = list(permissions or [])
        new: list[str] = []
        for key in old:
            for part in change.get(key, [key]):
                if part not in new:
                    new.append(part)
        if new != old:
            bind.execute(roles.update().where(roles.c.id == role_id).values(permissions=new))


def upgrade() -> None:
    _rewrite(SPLIT)


def downgrade() -> None:
    # Any of the new ones gives back the old combined permission.
    back: dict[str, list[str]] = {}
    for old, parts in SPLIT.items():
        for part in parts:
            back[part] = [old]
    back["inventory.costs"] = []
    _rewrite(back)
