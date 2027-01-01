"""Manager approval on a register: some actions need someone allowed to approve to type their PIN.

As on Square, Toast and Clover: a cashier without the approve permission asks a manager, who types
their own PIN on the same register. The shop chooses which actions need it (Settings > Manager
approval); the approver is recorded with the action. People who may approve never need a second PIN.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import throttle
from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.registers.models import Register
from app.modules.registers.pin_locks import approve_subject, count_register_pin
from app.modules.shop_settings.models import ShopSettings
from app.modules.shop_settings.schemas import ApprovalSettings
from app.modules.team.permissions import can


async def settings_of(session: AsyncSession, business_id: uuid.UUID) -> ApprovalSettings:
    row = await session.get(ShopSettings, business_id)
    stored: dict[str, Any] = (row.approvals if row else None) or {}
    return ApprovalSettings.model_validate(stored)


async def approve(
    session: AsyncSession,
    user: User,
    register: Register,
    *,
    needed: bool,
    pin: str | None,
    what: str,
) -> uuid.UUID | None:
    """The approver's id when a manager approved, None when no approval was needed."""
    if not needed or await can(session, user, "approvals.give"):
        return None
    if not pin:
        raise AppError(403, "approval_needed", f"{what} needs a manager's approval.")
    from app.modules.registers.service import works_at
    from app.modules.team.service import pin_digest

    # The same locks as the PIN pad, for this register.
    subject = approve_subject(register.id)
    await count_register_pin(session, register, throttle.APPROVE_DAY, subject)
    approver = await session.scalar(
        select(User).where(
            User.business_id == user.business_id,
            User.pin_hash == pin_digest(user.business_id, pin),
            User.is_active,
        )
    )
    if (
        approver is None
        or approver.id == user.id
        or not await can(session, approver, "approvals.give")
        or not await works_at(session, approver, register.branch_id)
    ):
        raise AppError(400, "invalid_approval", "Wrong PIN, or this person can't approve this here.")
    await throttle.clear(session, throttle.PIN, subject)
    await throttle.forgive(session, throttle.APPROVE_DAY, subject)
    return approver.id
