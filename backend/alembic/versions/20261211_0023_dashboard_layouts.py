"""Each shop user and platform admin can save their own dashboard layout

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("dashboard_layout", sa.JSON(), nullable=True))
    op.add_column("platform_admins", sa.Column("dashboard_layout", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("platform_admins", "dashboard_layout")
    op.drop_column("users", "dashboard_layout")
