"""Cash drawers that end by themselves overnight (drawer_sessions.auto_closed).

Revision ID: 0050
Revises: 0049
Create Date: 2026-12-23 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "drawer_sessions",
        sa.Column("auto_closed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    with op.batch_alter_table("drawer_sessions") as batch:
        batch.drop_column("auto_closed")
