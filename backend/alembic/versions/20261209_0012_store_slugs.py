"""Store web addresses: businesses.slug

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-09
"""

import re
import unicodedata
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Kept here (not imported) so the migration never changes when the app code does.
RESERVED = {
    "app",
    "api",
    "www",
    "admin",
    "mail",
    "ftp",
    "cpanel",
    "whm",
    "webmail",
    "demo",
    "test",
    "store",
    "shop",
}


def _slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")[:40].strip("-")
    if len(slug) < 3:
        slug = f"{slug}-store".strip("-")
    return f"{slug}-store" if slug in RESERVED else slug


def upgrade() -> None:
    op.add_column("businesses", sa.Column("slug", sa.String(40), nullable=True))
    connection = op.get_bind()
    used: set[str] = set()
    rows = connection.execute(
        sa.text("SELECT id, name FROM businesses ORDER BY created_at").columns(id=sa.Uuid())
    ).all()
    for business_id, name in rows:
        base = slug = _slugify(name)
        number = 1
        while slug in used:
            number += 1
            suffix = f"-{number}"
            slug = f"{base[: 40 - len(suffix)].rstrip('-')}{suffix}"
        used.add(slug)
        connection.execute(
            sa.text("UPDATE businesses SET slug = :slug WHERE id = :id").bindparams(
                sa.bindparam("id", type_=sa.Uuid())
            ),
            {"slug": slug, "id": business_id},
        )
    with op.batch_alter_table("businesses") as batch:
        batch.alter_column("slug", existing_type=sa.String(40), nullable=False)
        batch.create_unique_constraint("uq_businesses_slug", ["slug"])


def downgrade() -> None:
    with op.batch_alter_table("businesses") as batch:
        batch.drop_constraint("uq_businesses_slug", type_="unique")
        batch.drop_column("slug")
