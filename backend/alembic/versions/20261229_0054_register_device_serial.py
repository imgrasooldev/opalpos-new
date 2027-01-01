"""The number of the device each register runs on.

Revision ID: 0054
Revises: 0053
Create Date: 2026-12-29 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0054"
down_revision: str | None = "0053"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("registers", sa.Column("device_serial", sa.String(length=64), nullable=True))
    op.add_column("registers", sa.Column("device_serial_kind", sa.String(length=20), nullable=True))
    op.create_index(op.f("ix_registers_device_serial"), "registers", ["device_serial"])


def downgrade() -> None:
    op.drop_index(op.f("ix_registers_device_serial"), table_name="registers")
    op.drop_column("registers", "device_serial_kind")
    op.drop_column("registers", "device_serial")
