"""Sales on hold: park a cart, ring up someone else, pick it up again on any register at the location."""

import uuid
from datetime import UTC
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.customers.models import Customer
from app.modules.registers.models import Register
from app.modules.sales.models import HeldSale
from app.modules.sales.schemas import CartIn, HeldSaleOut, HoldIn
from app.modules.sales.service import _can_sell, _register, build_cart, open_branch, rules_of

# A location can keep this many on hold at once (a busy counter needs a handful, not hundreds).
MAX_HELD = 50


async def _out(session: AsyncSession, rows: list[HeldSale]) -> list[HeldSaleOut]:
    people = {
        u.id: u.name
        for u in await session.scalars(
            select(User).where(User.id.in_({r.user_id for r in rows if r.user_id}))
        )
    }
    registers = {
        r.id: r.name
        for r in await session.scalars(
            select(Register).where(Register.id.in_({r.register_id for r in rows if r.register_id}))
        )
    }
    customers = {
        c.id: " ".join(filter(None, [c.first_name, c.last_name])) or None
        for c in await session.scalars(
            select(Customer).where(Customer.id.in_({r.customer_id for r in rows if r.customer_id}))
        )
    }
    return [
        HeldSaleOut(
            id=r.id,
            name=r.name,
            customer_id=r.customer_id,
            customer_name=customers.get(r.customer_id) if r.customer_id else None,
            summary=r.summary,
            item_count=r.item_count,
            total=r.total,
            cashier=people.get(r.user_id) if r.user_id else None,
            register_name=registers.get(r.register_id) if r.register_id else None,
            # Stored in UTC; some databases hand it back without the zone.
            created_at=r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=UTC),
            cart=CartIn.model_validate(r.cart),
        )
        for r in rows
    ]


async def list_held(session: AsyncSession, user: User, token: str | None) -> list[HeldSaleOut]:
    await _can_sell(session, user)
    register = await _register(session, user, token)
    rows = list(
        await session.scalars(
            select(HeldSale)
            .where(HeldSale.business_id == user.business_id, HeldSale.branch_id == register.branch_id)
            .order_by(HeldSale.created_at.desc())
        )
    )
    return await _out(session, rows)


async def hold(session: AsyncSession, user: User, token: str | None, data: HoldIn) -> HeldSaleOut:
    await _can_sell(session, user)
    register = await _register(session, user, token)
    branch = await open_branch(session, register)
    count = len(
        list(
            await session.scalars(
                select(HeldSale.id).where(
                    HeldSale.business_id == user.business_id, HeldSale.branch_id == branch.id
                )
            )
        )
    )
    if count >= MAX_HELD:
        raise AppError(409, "too_many_held", "Too many sales on hold here. Finish or delete some first.")
    # Prices and items are checked now; they are worked out again when the sale is picked up.
    cart = (await build_cart(session, user, branch, data, await rules_of(session, user.business_id))).quote
    parts = [
        f"{line.product_name}{f' · {line.variant_name}' if line.variant_name else ''}"
        + (f" ({', '.join(m.name for m in line.modifiers)})" if line.modifiers else "")
        + (f" x{line.quantity.normalize():f}" if line.quantity != 1 else "")
        for line in cart.lines
    ]
    summary = ", ".join(parts)
    if len(summary) > 300:
        summary = summary[:297] + "..."
    row = HeldSale(
        business_id=user.business_id,
        branch_id=branch.id,
        register_id=register.id,
        user_id=user.id,
        customer_id=data.customer_id,
        name=(data.name or "").strip() or None,
        cart=CartIn.model_validate(data.model_dump()).model_dump(mode="json"),
        summary=summary,
        item_count=sum((line.quantity for line in cart.lines), Decimal(0)),
        total=cart.total,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return (await _out(session, [row]))[0]


async def _find(session: AsyncSession, user: User, token: str | None, held_id: uuid.UUID) -> HeldSale:
    await _can_sell(session, user)
    register = await _register(session, user, token)
    row = await session.get(HeldSale, held_id)
    if row is None or row.business_id != user.business_id or row.branch_id != register.branch_id:
        raise AppError(404, "not_found", "This sale isn't on hold any more.")
    return row


async def resume(session: AsyncSession, user: User, token: str | None, held_id: uuid.UUID) -> HeldSaleOut:
    """Load it back on this register; it leaves the list so no one else picks it up too."""
    row = await _find(session, user, token, held_id)
    out = (await _out(session, [row]))[0]
    await session.delete(row)
    await session.commit()
    return out


async def delete(session: AsyncSession, user: User, token: str | None, held_id: uuid.UUID) -> None:
    row = await _find(session, user, token, held_id)
    await session.delete(row)
    await session.commit()
