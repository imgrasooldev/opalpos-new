"""Cash drawer rules (blind count, safe drop reminder); counts keep what was expected

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("shop_settings") as batch:
        batch.add_column(sa.Column("drawer", sa.JSON(), nullable=True))
    with op.batch_alter_table("drawer_events") as batch:
        batch.add_column(sa.Column("expected", sa.Numeric(12, 2), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("drawer_events") as batch:
        batch.drop_column("expected")
    with op.batch_alter_table("shop_settings") as batch:
        batch.drop_column("drawer")
