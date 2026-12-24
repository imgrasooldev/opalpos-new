"""Registers that are locked after too many wrong PINs, and resetting that."""

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import throttle

# The PIN screen (per 15 minutes and per day) and a manager's approval on it.
PIN_LOCKS = (
    (throttle.PIN, "register"),
    (throttle.PIN_DAY, "register"),
    (throttle.PIN, "approve"),
)


async def pin_locks(session: AsyncSession) -> dict[uuid.UUID, datetime]:
    """Every register that refuses PINs right now, and until when."""
    locked: dict[uuid.UUID, datetime] = {}
    for rule in (throttle.PIN, throttle.PIN_DAY):
        for subject, until in (await throttle.locked_until(session, rule)).items():
            kind, _, register_id = subject.partition(":")
            if (rule, kind) in PIN_LOCKS:
                key = uuid.UUID(register_id)
                locked[key] = max(until, locked.get(key, until))
    return locked


async def clear_pins(session: AsyncSession, register_id: uuid.UUID) -> None:
    """Forget this register's wrong PINs (the caller commits)."""
    for rule, kind in PIN_LOCKS:
        await throttle.clear(session, rule, f"{kind}:{register_id}")
