"""Sales made while the internet was down: their receipt number, and what the owner should look at.

Revision ID: 0055
Revises: 0054
Create Date: 2026-12-29 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0055"
down_revision: str | None = "0054"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("registers", sa.Column("offline_no", sa.Integer(), nullable=True))
    op.create_index("uq_registers_offline_no", "registers", ["business_id", "offline_no"], unique=True)
    op.add_column("sales", sa.Column("offline_code", sa.String(length=20), nullable=True))
    op.add_column("sales", sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("sales", sa.Column("review", sa.JSON(), nullable=True))
    op.create_index("ix_sales_register_offline", "sales", ["register_id", "offline_code"])


def downgrade() -> None:
    op.drop_index("ix_sales_register_offline", table_name="sales")
    op.drop_column("sales", "review")
    op.drop_column("sales", "synced_at")
    op.drop_column("sales", "offline_code")
    op.drop_index("uq_registers_offline_no", table_name="registers")
    op.drop_column("registers", "offline_no")
