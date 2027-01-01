"""The unit every shop starts with is called Piece (pcs), no longer Each (ea).

Revision ID: 0058
Revises: 0057
Create Date: 2027-01-01 12:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0058"
down_revision: str | None = "0057"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _rename(name: str, short: str, to_name: str, to_short: str) -> None:
    # A shop that changed its unit, or already has one with the new name, keeps what it has.
    op.execute(
        f"""
        UPDATE units SET name = '{to_name}', abbreviation = '{to_short}'
        WHERE name = '{name}' AND abbreviation = '{short}'
          AND business_id NOT IN (
            SELECT business_id FROM units
            WHERE lower(name) = '{to_name.lower()}' OR lower(abbreviation) = '{to_short}'
          )
        """
    )
    op.execute(f"UPDATE library_products SET unit = '{to_name}' WHERE unit = '{name}'")


def upgrade() -> None:
    _rename("Each", "ea", "Piece", "pcs")


def downgrade() -> None:
    _rename("Piece", "pcs", "Each", "ea")
