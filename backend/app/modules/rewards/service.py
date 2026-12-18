"""Reward points: earn on sales, spend for money off, take back on returns, fix by hand."""

import uuid
from decimal import ROUND_FLOOR, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.addons.service import REWARDS, has_addon, require_addon
from app.modules.auth.models import User
from app.modules.customers.models import Customer
from app.modules.rewards.models import RewardEntry
from app.modules.rewards.schemas import CustomerPoints, PointsAdjust, RewardEntryOut
from app.modules.sales.models import Sale
from app.modules.shop_settings.models import ShopSettings
from app.modules.shop_settings.schemas import RewardSettings
from app.modules.team.permissions import can


async def settings_of(session: AsyncSession, business_id: uuid.UUID) -> RewardSettings:
    row = await session.get(ShopSettings, business_id)
    return RewardSettings.model_validate((row.rewards if row else None) or {})


async def rewards_on(session: AsyncSession, business_id: uuid.UUID) -> bool:
    return await has_addon(session, business_id, REWARDS)


def reward_value(points: int, rules: RewardSettings) -> Decimal:
    return ((points // rules.reward_points) * rules.reward_value).quantize(Decimal("0.01"))


def earned_on(amount: Decimal, rules: RewardSettings) -> int:
    """Points for what the customer paid before tax: whole dollars x points per dollar."""
    if amount <= 0:
        return 0
    return int(amount.to_integral_value(rounding=ROUND_FLOOR)) * rules.points_per_dollar


def add_points(
    session: AsyncSession,
    customer: Customer,
    points: int,
    kind: str,
    *,
    sale_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    note: str | None = None,
) -> None:
    if points == 0:
        return
    customer.points = (customer.points or 0) + points
    session.add(
        RewardEntry(
            business_id=customer.business_id,
            customer_id=customer.id,
            sale_id=sale_id,
            kind=kind,
            points=points,
            balance=customer.points,
            note=note,
            user_id=user_id,
        )
    )


async def _customer(session: AsyncSession, user: User, customer_id: uuid.UUID) -> Customer:
    customer = await session.get(Customer, customer_id)
    if customer is None or customer.business_id != user.business_id:
        raise AppError(404, "not_found", "Customer not found.")
    return customer


async def history(session: AsyncSession, user: User, customer_id: uuid.UUID) -> CustomerPoints:
    if not await can(session, user, "customers.view"):
        raise AppError(403, "forbidden", "You don't have permission to see customers.")
    customer = await _customer(session, user, customer_id)
    rules = await settings_of(session, user.business_id)
    rows = (
        await session.execute(
            select(RewardEntry, Sale.code, User.name)
            .outerjoin(Sale, Sale.id == RewardEntry.sale_id)
            .outerjoin(User, User.id == RewardEntry.user_id)
            .where(RewardEntry.customer_id == customer.id)
            .order_by(RewardEntry.created_at.desc())
            .limit(200)
        )
    ).all()
    rewards = customer.points // rules.reward_points if customer.points > 0 else 0
    return CustomerPoints(
        points=customer.points,
        rewards=rewards,
        value=str(reward_value(max(customer.points, 0), rules)),
        entries=[
            RewardEntryOut(
                id=entry.id,
                created_at=entry.created_at,
                kind=entry.kind,
                points=entry.points,
                balance=entry.balance,
                note=entry.note,
                sale_id=entry.sale_id,
                sale_code=code,
                by=name,
            )
            for entry, code, name in rows
        ],
    )


async def adjust(
    session: AsyncSession, user: User, customer_id: uuid.UUID, data: PointsAdjust
) -> CustomerPoints:
    """Add or take off points by hand (a goodwill gift, a fix), with a note for the history."""
    if not await can(session, user, "customers.edit"):
        raise AppError(403, "forbidden", "You don't have permission to change customers.")
    await require_addon(session, user.business_id, REWARDS)
    if data.points == 0:
        raise AppError(422, "no_points", "Enter the points to add or take off.")
    customer = await _customer(session, user, customer_id)
    if customer.points + data.points < 0:
        raise AppError(422, "too_few_points", f"The customer has {customer.points} points.")
    add_points(session, customer, data.points, "adjust", user_id=user.id, note=data.note.strip())
    await session.commit()
    return await history(session, user, customer_id)
