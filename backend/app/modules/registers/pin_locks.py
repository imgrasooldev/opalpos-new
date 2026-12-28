"""Wrong PINs on a register: 5 in 15 minutes, or 15 in a day, lock its PIN pad. Manager approval has the
same limits of its own. The owner hears of a day lock, and they or a manager can open it on the web."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import throttle
from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.registers.models import Register
from app.modules.team.permissions import PIN_SESSION_KEY


def pin_subject(register_id: uuid.UUID) -> str:
    return f"register:{register_id}"


def approve_subject(register_id: uuid.UUID) -> str:
    return f"approve:{register_id}"


def _locks(register_id: uuid.UUID) -> list[tuple[throttle.Rule, str]]:
    return [
        (throttle.PIN, pin_subject(register_id)),
        (throttle.REGISTER_PIN_DAY, pin_subject(register_id)),
        (throttle.PIN, approve_subject(register_id)),
        (throttle.APPROVE_DAY, approve_subject(register_id)),
    ]


async def count_register_pin(
    session: AsyncSession, register: Register, day: throttle.Rule, subject: str
) -> None:
    """Count one try before the PIN is checked. While the short lock is on, tries don't use up the day."""
    from app.modules.notifications.service import notify_owners

    await throttle.attempt(session, throttle.PIN, subject)
    try:
        await throttle.attempt(session, day, subject)
    except throttle.Locked as error:
        if error.fresh:
            what = "manager PINs" if day is throttle.APPROVE_DAY else "PINs"
            await notify_owners(
                session,
                register.business_id,
                kind="register_locked",
                level="warning",
                title=f"{register.name} is locked: too many wrong {what}",
                body=f"{day.tries} wrong {what} in a day. Someone may be guessing. "
                "Unlock it under Settings → Registers, or it opens by itself after 24 hours.",
                link="/settings/registers",
            )
            await session.commit()
        raise


async def locked_registers(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, datetime]:
    """The registers locked now, and until when."""
    found = await throttle.locked_until(session, [lock for id in ids for lock in _locks(id)])
    until: dict[uuid.UUID, datetime] = {}
    for register_id in ids:
        times = [found[s] for s in (pin_subject(register_id), approve_subject(register_id)) if s in found]
        if times:
            until[register_id] = datetime.fromtimestamp(max(times), UTC)
    return until


async def open_locks(session: AsyncSession, register: Register) -> None:
    """The caller commits."""
    for rule, subject in _locks(register.id):
        await throttle.clear(session, rule, subject)


async def unlock(session: AsyncSession, actor: User, register: Register) -> None:
    """Someone who may approve, in with their password: a PIN must not open the lock on guessing PINs."""
    from app.modules.registers.service import works_at
    from app.modules.team.permissions import can

    if session.info.get(PIN_SESSION_KEY):
        raise AppError(403, "own_login", "Log in with your password to do this.")
    if not await can(session, actor, "approvals.give") or not await works_at(
        session, actor, register.branch_id
    ):
        raise AppError(403, "forbidden", "You don't have permission to do this.")
    await open_locks(session, register)
    await session.commit()
