"""Temporary data made by a SaaS admin who opened a shop as its owner.

While such a session is active, the request's DB session carries ADMIN_TEMP_KEY in .info; every new
row whose table has the admin_temp_until column (AdminTempMixin) is stamped with that time.
The clean-up job deletes stamped rows once the time has passed.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, Table, delete, event, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.core.database import Base

ADMIN_TEMP_KEY = "admin_temp_until"


@event.listens_for(Session, "before_flush")
def _stamp_admin_rows(session: Session, _context: Any, _instances: Any) -> None:
    until = session.info.get(ADMIN_TEMP_KEY)
    if until is None:
        return
    for row in session.new:
        if hasattr(row, "admin_temp_until") and row.admin_temp_until is None:
            row.admin_temp_until = until


async def delete_expired_admin_rows(session: AsyncSession) -> int:
    """Delete every admin-made row whose time is up. Returns how many rows were deleted."""
    now = datetime.now(UTC)
    deleted = 0
    # Children before parents: reversed dependency order.
    for table in reversed(Base.metadata.sorted_tables):
        column = table.columns.get("admin_temp_until")
        if column is None:
            continue
        result = await session.execute(delete(table).where(column.is_not(None), column <= now))
        deleted += result.rowcount or 0  # type: ignore[attr-defined]
    await session.commit()
    return deleted


def _temp_tables() -> list[Table]:
    """Tables with admin-made rows, children before parents."""
    return [t for t in reversed(Base.metadata.sorted_tables) if "admin_temp_until" in t.columns]


def _of_business(table: Table, business_id: uuid.UUID) -> ColumnElement[bool] | None:
    """Rows of one business: by business_id, or through the parent row that has it (ticket messages)."""
    if "business_id" in table.columns:
        return table.c.business_id == business_id
    for fk in table.foreign_keys:
        parent = fk.column.table
        if "business_id" in parent.columns:
            return fk.parent.in_(select(fk.column).where(parent.c.business_id == business_id))
    return None


async def count_admin_rows(session: AsyncSession, business_id: uuid.UUID) -> int:
    """How many admin-made rows one shop still has."""
    total = 0
    for table in _temp_tables():
        shop = _of_business(table, business_id)
        if shop is None:
            continue
        where = table.c.admin_temp_until.is_not(None) & shop
        total += await session.scalar(select(func.count()).select_from(table).where(where)) or 0
    return total


async def delete_admin_rows(session: AsyncSession, business_id: uuid.UUID) -> int:
    """Delete one shop's admin-made rows now, whatever their time. The caller commits."""
    deleted = 0
    for table in _temp_tables():
        shop = _of_business(table, business_id)
        if shop is None:
            continue
        where = table.c.admin_temp_until.is_not(None) & shop
        result = await session.execute(delete(table).where(where))
        deleted += result.rowcount or 0  # type: ignore[attr-defined]
    return deleted
