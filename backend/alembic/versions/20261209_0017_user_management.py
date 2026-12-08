"""User management: shop roles, assigned admins, PIN switch, sales commission

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-09
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Same as app.modules.team.permissions.DEFAULT_ROLES at the time of writing.
DEFAULTS = [("Manager", ["branches.edit", "users.view"], False, "manager"), ("Cashier", [], True, "cashier")]


def upgrade() -> None:
    roles = op.create_table(
        "business_roles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.Column("pin_login", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name="fk_business_roles_business_id_businesses",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_business_roles"),
        sa.UniqueConstraint("business_id", "name", name="uq_business_roles_business_id"),
    )
    op.create_index("ix_business_roles_business_id", "business_roles", ["business_id"])
    op.create_table(
        "user_admins",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("admin_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_user_admins_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["admin_id"], ["users.id"], name="fk_user_admins_admin_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", "admin_id", name="pk_user_admins"),
    )
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("role_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("commission_percent", sa.Numeric(5, 2), nullable=True))
        batch.add_column(sa.Column("pin_failures", sa.Integer(), server_default="0", nullable=False))
        batch.add_column(sa.Column("pin_locked_until", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key(
            "fk_users_role_id_business_roles", "business_roles", ["role_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_index("ix_users_role_id", ["role_id"])
        batch.create_unique_constraint("uq_users_business_pin", ["business_id", "pin_hash"])
    with op.batch_alter_table("refresh_tokens") as batch:
        batch.add_column(sa.Column("via_user_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_refresh_tokens_via_user_id_users", "users", ["via_user_id"], ["id"], ondelete="CASCADE"
        )

    # Every shop gets the default roles; its managers and cashiers move onto them.
    bind = op.get_bind()
    # Old PINs (if any) were stored another way and can't be read: people set a new one.
    bind.execute(sa.text("UPDATE users SET pin_hash = NULL"))
    users = sa.table(
        "users", sa.column("role_id", sa.Uuid()), sa.column("business_id", sa.Uuid()), sa.column("role")
    )
    now = datetime.now(UTC)
    for (business_id,) in bind.execute(sa.text("SELECT id FROM businesses")).all():
        business_uuid = business_id if isinstance(business_id, uuid.UUID) else uuid.UUID(str(business_id))
        for name, permissions, pin_login, old_role in DEFAULTS:
            role_id = uuid.uuid7()
            op.bulk_insert(
                roles,
                [
                    {
                        "id": role_id,
                        "business_id": business_uuid,
                        "name": name,
                        "permissions": permissions,
                        "pin_login": pin_login,
                        "created_at": now,
                        "updated_at": now,
                    }
                ],
            )
            bind.execute(
                users.update()
                .where(users.c.business_id == business_uuid, sa.cast(users.c.role, sa.String) == old_role)
                .values(role_id=role_id)
            )


def downgrade() -> None:
    with op.batch_alter_table("refresh_tokens") as batch:
        batch.drop_constraint("fk_refresh_tokens_via_user_id_users", type_="foreignkey")
        batch.drop_column("via_user_id")
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("uq_users_business_pin", type_="unique")
        batch.drop_index("ix_users_role_id")
        batch.drop_constraint("fk_users_role_id_business_roles", type_="foreignkey")
        batch.drop_column("pin_locked_until")
        batch.drop_column("pin_failures")
        batch.drop_column("commission_percent")
        batch.drop_column("role_id")
    op.drop_table("user_admins")
    op.drop_index("ix_business_roles_business_id", table_name="business_roles")
    op.drop_table("business_roles")
