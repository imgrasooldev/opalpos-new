"""Temporary data made by a SaaS admin who opened a shop as its owner.

While such a session is active, the request's DB session carries ADMIN_TEMP_KEY in .info; every new
row whose table has the admin_temp_until column (AdminTempMixin) is stamped with that time.
The clean-up job deletes stamped rows once the time has passed.
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, event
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
