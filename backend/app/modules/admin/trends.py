"""Platform trends for the admin dashboard charts: growth, use, money and support over a chosen range."""

from collections import Counter
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import RefreshToken, User
from app.modules.billing.models import Payment, Plan, SubscriptionStatus
from app.modules.business.models import Business
from app.modules.support.models import Ticket

TrendRange = Literal["30d", "90d", "12m"]


class TrendPoint(BaseModel):
    start: date
    label: str
    signups: int
    active_shops: int
    collected_cents: int
    tickets_opened: int
    tickets_closed: int


class PeriodTotals(BaseModel):
    signups: int
    collected_cents: int
    tickets_opened: int
    tickets_closed: int


class PlanMix(BaseModel):
    plan: str
    paying: int
    trialing: int
    mrr_cents: int


class PlatformTrends(BaseModel):
    range: TrendRange
    points: list[TrendPoint]
    current: PeriodTotals
    previous: PeriodTotals
    plans: list[PlanMix]


def _buckets(range_: TrendRange, today: date) -> list[date]:
    """Start date of every bucket, oldest first: 30 days, 13 weeks (Mon) or 12 months."""
    if range_ == "30d":
        return [today - timedelta(days=offset) for offset in range(29, -1, -1)]
    if range_ == "90d":
        monday = today - timedelta(days=today.weekday())
        return [monday - timedelta(weeks=offset) for offset in range(12, -1, -1)]
    months: list[date] = []
    year, month = today.year, today.month
    for _ in range(12):
        months.append(date(year, month, 1))
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return months[::-1]


def _label(range_: TrendRange, start: date) -> str:
    if range_ == "12m":
        return start.strftime("%b %y") if start.month == 1 else start.strftime("%b")
    return f"{start.strftime('%b')} {start.day}"


def _day(value: datetime | date) -> date:
    if isinstance(value, datetime):
        aware = value if value.tzinfo else value.replace(tzinfo=UTC)
        return aware.astimezone(UTC).date()
    return value


def _bucket_of(starts: list[date], day: date) -> int | None:
    """Index of the last bucket that starts on or before the day."""
    if day < starts[0]:
        return None
    index = 0
    for i, start in enumerate(starts):
        if start <= day:
            index = i
        else:
            break
    return index


def _count(starts: list[date], days: Iterable[date]) -> Counter[int]:
    counts: Counter[int] = Counter()
    for day in days:
        if (index := _bucket_of(starts, day)) is not None:
            counts[index] += 1
    return counts


async def platform_trends(
    session: AsyncSession, range_: TrendRange, now: datetime | None = None
) -> PlatformTrends:
    now = now or datetime.now(UTC)
    today = now.date()
    starts = _buckets(range_, today)
    span = today - starts[0] + timedelta(days=1)
    prev_start = starts[0] - span
    since = datetime.combine(prev_start, datetime.min.time(), tzinfo=UTC)
    current_from = starts[0]

    signup_days = [
        _day(d)
        for d in await session.scalars(select(Business.created_at).where(Business.created_at >= since))
    ]
    payments = [
        (_day(day), cents)
        for day, cents in (
            await session.execute(
                select(Payment.received_on, Payment.amount_cents).where(Payment.received_on >= prev_start)
            )
        ).all()
    ]
    opened_days = [
        _day(d) for d in await session.scalars(select(Ticket.created_at).where(Ticket.created_at >= since))
    ]
    closed_days = [
        _day(d)
        for d in await session.scalars(
            select(Ticket.closed_at).where(Ticket.closed_at.is_not(None), Ticket.closed_at >= since)
        )
        if d is not None
    ]
    logins = (
        await session.execute(
            select(User.business_id, RefreshToken.created_at)
            .join(User, User.id == RefreshToken.user_id)
            .where(RefreshToken.created_at >= datetime.combine(current_from, datetime.min.time(), tzinfo=UTC))
        )
    ).all()

    signups = _count(starts, signup_days)
    opened = _count(starts, opened_days)
    closed = _count(starts, closed_days)
    collected: Counter[int] = Counter()
    for day, cents in payments:
        if (index := _bucket_of(starts, day)) is not None:
            collected[index] += cents
    active: dict[int, set[object]] = {}
    for business_id, created in logins:
        if business_id is not None and (index := _bucket_of(starts, _day(created))) is not None:
            active.setdefault(index, set()).add(business_id)

    points = [
        TrendPoint(
            start=start,
            label=_label(range_, start),
            signups=signups[i],
            active_shops=len(active.get(i, ())),
            collected_cents=collected[i],
            tickets_opened=opened[i],
            tickets_closed=closed[i],
        )
        for i, start in enumerate(starts)
    ]

    def before(days: Iterable[date]) -> int:
        return sum(1 for d in days if prev_start <= d < current_from)

    previous = PeriodTotals(
        signups=before(signup_days),
        collected_cents=sum(c for d, c in payments if prev_start <= d < current_from),
        tickets_opened=before(opened_days),
        tickets_closed=before(closed_days),
    )
    current = PeriodTotals(
        signups=sum(p.signups for p in points),
        collected_cents=sum(p.collected_cents for p in points),
        tickets_opened=sum(p.tickets_opened for p in points),
        tickets_closed=sum(p.tickets_closed for p in points),
    )

    paying_states = [SubscriptionStatus.Active, SubscriptionStatus.PastDue]
    rows = (
        await session.execute(
            select(Plan.name, Plan.price_monthly_cents, Business.subscription_status, func.count(Business.id))
            .join(Plan, Plan.id == Business.plan_id)
            .where(Business.is_active)
            .group_by(Plan.name, Plan.price_monthly_cents, Plan.sort_order, Business.subscription_status)
            .order_by(Plan.sort_order)
        )
    ).all()
    plans: dict[str, PlanMix] = {}
    for name, price, status, count in rows:
        mix = plans.setdefault(name, PlanMix(plan=name, paying=0, trialing=0, mrr_cents=0))
        if status in paying_states:
            mix.paying += count
            mix.mrr_cents += price * count
        elif status == SubscriptionStatus.Trialing:
            mix.trialing += count

    return PlatformTrends(
        range=range_, points=points, current=current, previous=previous, plans=list(plans.values())
    )
