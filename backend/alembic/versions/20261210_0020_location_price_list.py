"""A location can sell at a price list's prices (e.g. a shop in a pricier area)

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("branches") as batch:
        batch.add_column(sa.Column("price_list_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_branches_price_list_id_price_lists",
            "price_lists",
            ["price_list_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("branches") as batch:
        batch.drop_constraint("fk_branches_price_list_id_price_lists", type_="foreignkey")
        batch.drop_column("price_list_id")
