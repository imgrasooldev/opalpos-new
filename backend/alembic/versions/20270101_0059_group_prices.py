"""A customer group can have a price list.

Revision ID: 0059
Revises: 0058
Create Date: 2027-01-01 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0059"
down_revision: str | None = "0058"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("customer_groups") as table:
        table.add_column(sa.Column("price_list_id", sa.Uuid(), nullable=True))
        table.create_foreign_key(
            "fk_customer_groups_price_list_id", "price_lists", ["price_list_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("customer_groups") as table:
        table.drop_constraint("fk_customer_groups_price_list_id", type_="foreignkey")
        table.drop_column("price_list_id")
