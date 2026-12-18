"""Card machines: set them up per register, send card payments, and use approved ones in a sale."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.addons.service import CARD_MACHINES, has_addon, require_addon
from app.modules.auth.models import User
from app.modules.business.models import Branch
from app.modules.registers.models import Register
from app.modules.registers.service import device_register, works_at
from app.modules.team.permissions import can
from app.modules.terminals.models import CardPayment, CardTerminal
from app.modules.terminals.providers import PROVIDERS, provider_of
from app.modules.terminals.schemas import CardPaymentIn, CardPaymentOut, TerminalIn, TerminalOut


async def _out(session: AsyncSession, rows: list[CardTerminal]) -> list[TerminalOut]:
    branches = dict(
        (
            await session.execute(
                select(Branch.id, Branch.name).where(Branch.id.in_({r.branch_id for r in rows}))
            )
        ).all()
    )
    registers = dict(
        (
            await session.execute(
                select(Register.id, Register.name).where(
                    Register.id.in_({r.register_id for r in rows if r.register_id})
                )
            )
        ).all()
    )
    out = []
    for r in rows:
        provider = PROVIDERS.get(r.provider)
        ready = provider.readiness(r) if provider else None
        out.append(
            TerminalOut(
                id=r.id,
                name=r.name,
                branch_id=r.branch_id,
                branch_name=branches.get(r.branch_id, ""),
                register_id=r.register_id,
                register_name=registers.get(r.register_id) if r.register_id else None,
                provider=r.provider,
                provider_name=provider.name if provider else r.provider,
                settings={k: str(v) for k, v in (r.settings or {}).items()},
                is_active=r.is_active,
                ready=bool(ready and ready.ready),
                note=ready.note if ready else None,
            )
        )
    return out


async def _can_view(session: AsyncSession, user: User) -> None:
    if not (await can(session, user, "registers.view") or await can(session, user, "registers.edit")):
        raise AppError(403, "forbidden", "You don't have permission to see card machines.")


async def list_terminals(session: AsyncSession, user: User) -> list[TerminalOut]:
    await _can_view(session, user)
    rows = list(
        await session.scalars(
            select(CardTerminal)
            .where(CardTerminal.business_id == user.business_id)
            .order_by(CardTerminal.name)
        )
    )
    return await _out(session, rows)


async def _check(
    session: AsyncSession, user: User, data: TerminalIn, current: CardTerminal | None
) -> dict[str, str]:
    branch = await session.get(Branch, data.branch_id)
    if branch is None or branch.business_id != user.business_id:
        raise AppError(404, "not_found", "Location not found.")
    if data.register_id:
        register = await session.get(Register, data.register_id)
        if register is None or register.business_id != user.business_id:
            raise AppError(404, "not_found", "Register not found.")
        if register.branch_id != data.branch_id:
            raise AppError(422, "wrong_location", "That register is at another location.")
        taken = await session.scalar(
            select(CardTerminal).where(
                CardTerminal.register_id == data.register_id,
                CardTerminal.id != (current.id if current else uuid.uuid4()),
            )
        )
        if taken is not None:
            raise AppError(
                409, "register_has_terminal", f"{register.name} already has a card machine ({taken.name})."
            )
    return provider_of(data.provider).check_settings(data.settings)


async def add_terminal(session: AsyncSession, user: User, data: TerminalIn) -> TerminalOut:
    await require_addon(session, user.business_id, CARD_MACHINES)
    settings = await _check(session, user, data, None)
    row = CardTerminal(
        business_id=user.business_id,
        branch_id=data.branch_id,
        register_id=data.register_id,
        name=data.name,
        provider=data.provider,
        settings=settings,
        is_active=data.is_active,
    )
    session.add(row)
    await session.commit()
    return (await _out(session, [row]))[0]


async def _terminal(session: AsyncSession, user: User, terminal_id: uuid.UUID) -> CardTerminal:
    row = await session.get(CardTerminal, terminal_id)
    if row is None or row.business_id != user.business_id:
        raise AppError(404, "not_found", "Card machine not found.")
    return row


async def update_terminal(
    session: AsyncSession, user: User, terminal_id: uuid.UUID, data: TerminalIn
) -> TerminalOut:
    row = await _terminal(session, user, terminal_id)
    if data.is_active:
        await require_addon(session, user.business_id, CARD_MACHINES)
    row.settings = await _check(session, user, data, row)
    row.name = data.name
    row.branch_id = data.branch_id
    row.register_id = data.register_id
    row.provider = data.provider
    row.is_active = data.is_active
    await session.commit()
    return (await _out(session, [row]))[0]


async def delete_terminal(session: AsyncSession, user: User, terminal_id: uuid.UUID) -> None:
    row = await _terminal(session, user, terminal_id)
    await session.delete(row)
    await session.commit()


# ---------- On the register ----------


async def _here(session: AsyncSession, user: User, token: str | None) -> tuple[Register, CardTerminal | None]:
    if not await can(session, user, "sales.sell"):
        raise AppError(403, "forbidden", "You don't have permission to make sales.")
    register = await device_register(session, user, token)
    if not await works_at(session, user, register.branch_id):
        raise AppError(403, "not_this_location", "You aren't set up to work at this location.")
    terminal = await session.scalar(
        select(CardTerminal).where(CardTerminal.register_id == register.id, CardTerminal.is_active.is_(True))
    )
    return register, terminal


async def terminal_here(session: AsyncSession, user: User, token: str | None) -> TerminalOut | None:
    _, terminal = await _here(session, user, token)
    if terminal is None or not await has_addon(session, user.business_id, CARD_MACHINES):
        return None
    return (await _out(session, [terminal]))[0]


def _payment_out(payment: CardPayment, terminal: CardTerminal | None) -> CardPaymentOut:
    def aware(value: datetime | None) -> datetime | None:
        return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value

    return CardPaymentOut(
        id=payment.id,
        terminal_name=terminal.name if terminal else None,
        amount=payment.amount,
        status=payment.status,
        message=payment.message,
        card_brand=payment.card_brand,
        last4=payment.last4,
        auth_code=payment.auth_code,
        created_at=aware(payment.created_at) or datetime.now(UTC),
        completed_at=aware(payment.completed_at),
    )


async def start_payment(
    session: AsyncSession, user: User, token: str | None, data: CardPaymentIn
) -> CardPaymentOut:
    register, terminal = await _here(session, user, token)
    await require_addon(session, user.business_id, CARD_MACHINES)
    if terminal is None:
        raise AppError(
            409, "no_terminal", "This register has no card machine. Add one under Registers > Card machines."
        )
    provider = provider_of(terminal.provider)
    busy = await session.scalar(
        select(CardPayment).where(CardPayment.terminal_id == terminal.id, CardPayment.status == "waiting")
    )
    if busy is not None:
        await provider.refresh(terminal, busy)
        if busy.status == "waiting":
            raise AppError(409, "terminal_busy", "The card machine is still waiting on another payment.")
    payment = CardPayment(
        business_id=user.business_id,
        terminal_id=terminal.id,
        register_id=register.id,
        user_id=user.id,
        provider=terminal.provider,
        amount=data.amount,
        status="waiting",
        created_at=datetime.now(UTC),
    )
    await provider.start(terminal, payment)
    session.add(payment)
    await session.commit()
    return _payment_out(payment, terminal)


async def _payment(
    session: AsyncSession, user: User, token: str | None, payment_id: uuid.UUID
) -> tuple[CardPayment, CardTerminal | None]:
    register, _ = await _here(session, user, token)
    payment = await session.get(CardPayment, payment_id)
    if payment is None or payment.business_id != user.business_id or payment.register_id != register.id:
        raise AppError(404, "not_found", "Card payment not found.")
    terminal = await session.get(CardTerminal, payment.terminal_id) if payment.terminal_id else None
    return payment, terminal


async def get_payment(
    session: AsyncSession, user: User, token: str | None, payment_id: uuid.UUID
) -> CardPaymentOut:
    payment, terminal = await _payment(session, user, token, payment_id)
    if payment.status == "waiting":
        await provider_of(payment.provider).refresh(terminal, payment)
        await session.commit()
    return _payment_out(payment, terminal)


async def cancel_payment(
    session: AsyncSession, user: User, token: str | None, payment_id: uuid.UUID
) -> CardPaymentOut:
    payment, terminal = await _payment(session, user, token, payment_id)
    provider = provider_of(payment.provider)
    if payment.status == "waiting":
        await provider.refresh(terminal, payment)
    if payment.status == "waiting":
        await provider.cancel(terminal, payment)
        payment.completed_at = datetime.now(UTC)
    await session.commit()
    return _payment_out(payment, terminal)


async def void_payment(
    session: AsyncSession, user: User, token: str | None, payment_id: uuid.UUID
) -> CardPaymentOut:
    """Take back an approved card payment that no sale used (the cart was given up)."""
    payment, terminal = await _payment(session, user, token, payment_id)
    if payment.status != "approved":
        raise AppError(409, "not_approved", "Only an approved card payment can be voided.")
    if payment.sale_id is not None:
        raise AppError(409, "used", "This payment is part of a sale. Do a return instead.")
    await provider_of(payment.provider).void(terminal, payment)
    await session.commit()
    return _payment_out(payment, terminal)


async def claim(
    session: AsyncSession, user: User, register: Register, payment_id: uuid.UUID, amount: Decimal
) -> CardPayment:
    """An approved card payment from this register, not used yet, for exactly this amount."""
    payment = await session.get(CardPayment, payment_id, with_for_update=True)
    if payment is None or payment.business_id != user.business_id or payment.register_id != register.id:
        raise AppError(404, "card_payment", "Card payment not found on this register.")
    if payment.status != "approved":
        raise AppError(409, "card_not_approved", "That card payment wasn't approved.")
    if payment.sale_id is not None:
        raise AppError(409, "card_used", "That card payment is already part of a sale.")
    if payment.amount != amount:
        raise AppError(422, "card_amount", f"The card machine took ${payment.amount}, not ${amount}.")
    return payment


def card_words(payment: CardPayment) -> str:
    """What the receipt and sale show: "Visa ••4242 · Auth 123456"."""
    parts = [p for p in [payment.card_brand, f"••{payment.last4}" if payment.last4 else None] if p]
    if payment.auth_code:
        parts.append(f"Auth {payment.auth_code}")
    return " · ".join(parts)[:60]
