"""Bring back a deleted shop from its backup ZIP (Admin → Backups → Restore a shop).

Only a shop that no longer exists is restored: an existing shop is never overwritten. The ZIP is
checked first (what's in it, and anything that would clash: the shop's web address, usernames,
emails, phones). The restore runs in one transaction: all of it or nothing.

Backups have no passwords or PINs, so restored people sign in with "Forgot password", and
registers are paired again.
"""

import base64
import io
import json
import uuid
import zipfile
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from sqlalchemy import JSON, Date, DateTime, LargeBinary, Numeric, Table, Time, Uuid, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.admin.audit import audit
from app.modules.admin.backup import FORMAT, SECRET_COLUMNS, _schema_version, backup_tables
from app.modules.admin.models import PlatformAdmin
from app.modules.auth.models import User
from app.modules.business.models import Business

MAX_BYTES = 200 * 1024 * 1024
BATCH = 500
NO_PASSWORD = "!restored"  # not a hash: no password matches it until "Forgot password"


class RestoreCheck(BaseModel):
    ok: bool
    business_id: uuid.UUID | None = None
    name: str | None = None
    slug: str | None = None
    made_at: str | None = None
    made_by: str | None = None
    rows: int = 0
    tables: int = 0
    people: int = 0
    problems: list[str] = []
    warnings: list[str] = []


class RestoreResult(BaseModel):
    business_id: uuid.UUID
    name: str
    rows: int
    skipped: int
    people: int


def _open(data: bytes) -> tuple[zipfile.ZipFile, dict[str, Any]]:
    if len(data) > MAX_BYTES:
        raise AppError(413, "too_big", "The file is over 200 MB.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        manifest = json.loads(archive.read("manifest.json"))
    except (zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise AppError(422, "not_a_backup", "This is not an OpalPOS backup ZIP.") from exc
    if not isinstance(manifest, dict) or manifest.get("app") != "OpalPOS":
        raise AppError(422, "not_a_backup", "This is not an OpalPOS backup ZIP.")
    if manifest.get("format") != FORMAT:
        raise AppError(422, "wrong_format", "This backup was made by a different OpalPOS version.")
    if manifest.get("scope") != "shop" or not manifest.get("business"):
        raise AppError(
            422, "not_a_shop_backup", "This is a full backup. Only a one-shop backup can be restored here."
        )
    return archive, manifest


def _lines(archive: zipfile.ZipFile, table: str) -> list[dict[str, Any]]:
    try:
        raw = archive.read(f"tables/{table}.jsonl")
    except KeyError:
        return []
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def _decode(table: Table, row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, value in row.items():
        column = table.c[name]
        kind = column.type
        if name in SECRET_COLUMNS:
            value = NO_PASSWORD if name == "password_hash" and not column.nullable else None
        elif value is None or isinstance(kind, JSON):
            pass
        elif isinstance(kind, DateTime):
            value = datetime.fromisoformat(value)
        elif isinstance(kind, Date):
            value = date.fromisoformat(value)
        elif isinstance(kind, Time):
            value = time.fromisoformat(value)
        elif isinstance(kind, Uuid):
            value = uuid.UUID(value)
        elif isinstance(kind, Numeric) and kind.asdecimal:
            value = Decimal(str(value))
        elif isinstance(kind, LargeBinary):
            value = base64.b64decode(value)
        out[name] = value
    return out


def _shop_tables(archive: zipfile.ZipFile) -> list[Table]:
    names = {
        name[len("tables/") : -len(".jsonl")] for name in archive.namelist() if name.startswith("tables/")
    }
    return [table for table in backup_tables() if table.name in names]


def _clash_problems(
    manifest: dict[str, Any], users: list[dict[str, Any]]
) -> list[tuple[Any, str, list[str]]]:
    """(where clause, what, values) for things that must be free: web address, usernames, emails, phones."""
    checks: list[tuple[Any, str, list[str]]] = [
        (Business.slug, "web address", [manifest["business"]["slug"]])
    ]
    for field, label in (("username", "username"), ("email", "email"), ("phone", "phone")):
        values = [str(u[field]) for u in users if u.get(field)]
        if values:
            checks.append((getattr(User, field), label, values))
    return checks


async def check(session: AsyncSession, data: bytes) -> RestoreCheck:
    archive, manifest = _open(data)
    shop = manifest["business"]
    result = RestoreCheck(
        ok=False,
        business_id=uuid.UUID(shop["id"]),
        name=shop.get("name"),
        slug=shop.get("slug"),
        made_at=manifest.get("made_at"),
        made_by=manifest.get("made_by"),
        rows=sum(int(n) for n in (manifest.get("tables") or {}).values()),
        tables=len(manifest.get("tables") or {}),
    )
    known = {table.name: table for table in backup_tables()}
    for name in manifest.get("tables") or {}:
        if name not in known:
            result.problems.append(
                f'The backup has a table this OpalPOS doesn\'t know ("{name}"). Update first.'
            )
    for table in _shop_tables(archive):
        first = next(iter(_lines(archive, table.name)), None)
        if first:
            extra = [c for c in first if c not in table.c]
            if extra:
                result.problems.append(
                    f"The backup is newer than this OpalPOS ({table.name}: {', '.join(extra[:3])}). Update first."
                )
    if manifest.get("schema_version") != await _schema_version(session):
        result.warnings.append(
            "Made with a different version of the database. Missing fields get their defaults."
        )
    users = _lines(archive, "users")
    result.people = len(users)
    if await session.get(Business, result.business_id) is not None:
        result.problems.append("This shop still exists. Restore only brings back a shop that was deleted.")
    else:
        for column, label, values in _clash_problems(manifest, users):
            taken = list(await session.scalars(select(column).where(column.in_(values)).limit(5)))
            if taken:
                result.problems.append(
                    f"Already used by another shop ({label}): {', '.join(map(str, taken))}"
                )
    if result.people:
        result.warnings.append(
            f"{result.people} {'person' if result.people == 1 else 'people'} will sign in with "
            '"Forgot password" (backups have no passwords or PINs).'
        )
    result.ok = not result.problems
    return result


async def _existing_keys(session: AsyncSession, table: Table, rows: list[dict[str, Any]]) -> set[Any]:
    """Primary keys already in the database (e.g. audit rows that stayed when the shop was deleted)."""
    primary = list(table.primary_key.columns)
    if len(primary) != 1 or not rows:
        return set()
    key = primary[0]
    found: set[Any] = set()
    values = [row[key.name] for row in rows if row.get(key.name) is not None]
    for start in range(0, len(values), BATCH):
        found.update(await session.scalars(select(key).where(key.in_(values[start : start + BATCH]))))
    return found


async def _drop_missing_links(
    session: AsyncSession, table: Table, rows: list[dict[str, Any]], shop_tables: set[str]
) -> None:
    """A link to something outside the shop that is gone (a removed admin, a deleted plan) becomes empty."""
    for column in table.c:
        for fk in column.foreign_keys:
            parent = fk.column.table
            if not isinstance(parent, Table) or parent.name in shop_tables or not column.nullable:
                continue
            wanted = {row[column.name] for row in rows if row.get(column.name) is not None}
            if not wanted:
                continue
            there = set(await session.scalars(select(fk.column).where(fk.column.in_(list(wanted)))))
            for row in rows:
                if row.get(column.name) is not None and row[column.name] not in there:
                    row[column.name] = None


async def restore(session: AsyncSession, admin: PlatformAdmin, data: bytes, confirm: str) -> RestoreResult:
    report = await check(session, data)
    if not report.ok:
        raise AppError(409, "cannot_restore", report.problems[0])
    if confirm.strip().lower() != (report.slug or "").lower():
        raise AppError(422, "confirm", f'Type the shop\'s web address "{report.slug}" to confirm.')
    archive, _ = _open(data)
    tables = _shop_tables(archive)
    names = {table.name for table in tables}
    inserted = skipped = 0
    try:
        for table in tables:
            rows = [_decode(table, row) for row in _lines(archive, table.name)]
            await _drop_missing_links(session, table, rows, names)
            existing = await _existing_keys(session, table, rows)
            primary = list(table.primary_key.columns)
            if existing and len(primary) == 1:
                fresh = [row for row in rows if row.get(primary[0].name) not in existing]
                skipped += len(rows) - len(fresh)
                rows = fresh
                if "business_id" in table.c:
                    # Kept when the shop was deleted, without the link (invoices, payments, audit): link again.
                    await session.execute(
                        update(table)
                        .where(primary[0].in_(list(existing)), table.c.business_id.is_(None))
                        .values(business_id=report.business_id)
                    )
            for start in range(0, len(rows), BATCH):
                await session.execute(table.insert(), rows[start : start + BATCH])
            inserted += len(rows)
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(
            409, "cannot_restore", "Something in the backup clashes with data already here."
        ) from exc
    business = await session.get(Business, report.business_id)
    assert business is not None
    audit(
        session,
        admin,
        "restored_shop",
        f"From a backup made {(report.made_at or '')[:16].replace('T', ' ')} UTC: {inserted:,} rows",
        business,
    )
    await session.commit()
    return RestoreResult(
        business_id=business.id, name=business.name, rows=inserted, skipped=skipped, people=report.people
    )
