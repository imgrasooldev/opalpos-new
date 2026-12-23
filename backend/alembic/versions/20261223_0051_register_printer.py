"""The receipt printer that opens a register's cash drawer (registers.printer).

Revision ID: 0051
Revises: 0050
Create Date: 2026-12-23 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("registers", sa.Column("printer", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("registers") as batch:
        batch.drop_column("printer")
