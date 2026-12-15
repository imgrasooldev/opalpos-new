"""Backups for SaaS admins: every shop at once, or one shop.

A backup is a ZIP: README.txt, manifest.json (when, what, rows per table) and one JSON Lines file per
table in tables/ (one row per line, values kept exactly: ids, cents, times in UTC).

Never in a backup: passwords, PINs, two-step secrets, recovery codes, sign-in and pairing tokens,
and the short-lived tables behind them. The nightly server backup (pg_dump, 14 days) is the
copy for a full restore of the server; this one is for keeping, moving or checking data.
"""

import base64
import json
import tempfile
import uuid
import zipfile
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import IO, Any

from sqlalchemy import ColumnElement, Table, inspect, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base
from app.core.errors import AppError
from app.modules.business.models import Business

FORMAT = 1
BATCH = 1000

# Short-lived sign-in data: never backed up.
SKIP_TABLES = frozenset({"auth_throttles", "refresh_tokens", "password_reset_codes", "admin_reset_codes"})
# Secrets: the column is kept (so the file has the same shape as the table) but always empty.
SECRET_COLUMNS = frozenset(
    {
        "password_hash",
        "pin_hash",
        "totp_secret",
        "recovery_codes",
        "code_hash",
        "token_hash",
        "pair_code_hash",
        "device_token_hash",
    }
)

README = """OpalPOS backup
==============

What:  {scope}
Made:  {made} (UTC)
Rows:  {rows:,} in {tables} tables

manifest.json      when it was made, by whom, and the rows in each table
tables/<name>.jsonl  one table each, one row per line (JSON)

Ids are UUIDs, money is in cents (US dollars), times are UTC.
Not included: passwords, PINs, two-step secrets and sign-in tokens.
People sign in again with "Forgot password" after a restore.
"""


def _value(value: object) -> object:
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, datetime):
        stamp = value if value.tzinfo else value.replace(tzinfo=UTC)
        return stamp.astimezone(UTC).isoformat()
    if isinstance(value, date | time):
        return value.isoformat()
    if isinstance(value, uuid.UUID | Decimal):
        return str(value)
    if isinstance(value, bytes | bytearray | memoryview):
        return base64.b64encode(bytes(value)).decode()
    if isinstance(value, dict | list):
        return value
    return str(value)


def backup_tables() -> list[Table]:
    """Every table that goes in a backup, parents before children (so a restore can follow the order)."""
    return [table for table in Base.metadata.sorted_tables if table.name not in SKIP_TABLES]


def _shop_filter(table: Table, business_id: uuid.UUID) -> ColumnElement[bool] | None:
    """Rows of `table` that belong to one shop, or None when the table holds no shop data."""
    if table.name == "businesses":
        return table.c.id == business_id
    if "business_id" in table.c:
        return table.c.business_id == business_id
    # A table without business_id belongs to the shop through its parent (e.g. drawer_events).
    for column in table.c:
        for key in column.foreign_keys:
            parent = key.column.table
            if isinstance(parent, Table) and "business_id" in parent.c:
                owned = select(key.column).where(parent.c.business_id == business_id)
                return column.in_(owned.scalar_subquery())
    return None


async def _rows(
    session: AsyncSession, table: Table, where: ColumnElement[bool] | None
) -> AsyncIterator[dict[str, Any]]:
    query = select(table)
    if where is not None:
        query = query.where(where)
    primary = list(table.primary_key.columns)
    if primary:
        query = query.order_by(*primary)
    result = await session.stream(query.execution_options(yield_per=BATCH))
    async for row in result.mappings():
        yield {name: None if name in SECRET_COLUMNS else _value(value) for name, value in row.items()}


async def _schema_version(session: AsyncSession) -> str | None:
    connection = await session.connection()
    has_table = await connection.run_sync(lambda sync: inspect(sync).has_table("alembic_version"))
    if not has_table:  # tests build the schema without Alembic
        return None
    return (await session.execute(text("SELECT version_num FROM alembic_version"))).scalar()


async def write_backup(
    session: AsyncSession, out: IO[bytes], *, business_id: uuid.UUID | None, made_by: str
) -> dict[str, int]:
    """Write the backup ZIP to `out`; returns rows per table. One shop when `business_id` is set."""
    version = await _schema_version(session)
    business: Business | None = None
    if business_id is not None:
        business = await session.get(Business, business_id)
        if business is None:
            raise AppError(404, "not_found", "Business not found.")
    made = datetime.now(UTC)
    counts: dict[str, int] = {}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for table in backup_tables():
            where = None
            if business_id is not None:
                where = _shop_filter(table, business_id)
                if where is None:
                    continue  # platform-only table (plans, admins, settings...)
            count = 0
            with archive.open(f"tables/{table.name}.jsonl", "w", force_zip64=True) as entry:
                async for row in _rows(session, table, where):
                    entry.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode())
                    entry.write(b"\n")
                    count += 1
            counts[table.name] = count
        scope = f"One shop: {business.name} ({business.slug})" if business else "All shops (full platform)"
        manifest = {
            "format": FORMAT,
            "app": "OpalPOS",
            "scope": "shop" if business else "all",
            "business": {"id": str(business.id), "name": business.name, "slug": business.slug}
            if business
            else None,
            "made_at": made.isoformat(),
            "made_by": made_by,
            "schema_version": version,
            "tables": counts,
            "left_out": {"tables": sorted(SKIP_TABLES), "columns": sorted(SECRET_COLUMNS)},
        }
        archive.writestr("manifest.json", json.dumps(manifest, indent=2))
        archive.writestr(
            "README.txt",
            README.format(
                scope=scope,
                made=f"{made:%Y-%m-%d %H:%M}",
                rows=sum(counts.values()),
                tables=len(counts),
            ),
        )
    return counts


def file_name(business: Business | None) -> str:
    stamp = f"{datetime.now(UTC):%Y-%m-%d-%H%M}"
    return f"opalpos-backup-{business.slug}-{stamp}.zip" if business else f"opalpos-backup-all-{stamp}.zip"


def spool() -> IO[bytes]:
    """Up to 32 MB in memory, then a temp file."""
    return tempfile.SpooledTemporaryFile(max_size=32 * 1024 * 1024)


def chunks(file: IO[bytes], size: int = 256 * 1024) -> Iterator[bytes]:
    file.seek(0)
    try:
        while chunk := file.read(size):
            yield chunk
    finally:
        file.close()
