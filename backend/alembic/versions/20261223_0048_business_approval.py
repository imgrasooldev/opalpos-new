"""New shops wait for a super admin (businesses.approved_at). Shops from before are approved.

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-23 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("businesses", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE businesses SET approved_at = created_at")


def downgrade() -> None:
    with op.batch_alter_table("businesses") as batch:
        batch.drop_column("approved_at")
