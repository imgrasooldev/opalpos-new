"""Registers remember the app build and browser they last used

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("registers") as batch:
        batch.add_column(sa.Column("app_version", sa.String(40)))
        batch.add_column(sa.Column("browser", sa.String(60)))


def downgrade() -> None:
    with op.batch_alter_table("registers") as batch:
        batch.drop_column("browser")
        batch.drop_column("app_version")
