"""Platform trends for the admin dashboard charts: growth, use, money and support from one day to another."""

from collections import Counter
from collections.abc import Iterable
from datetime import UTC, date, datetime

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.periods import Period, Unit, local_day, make_period, since, zone
from app.modules.auth.models import RefreshToken, User
from app.modules.billing.models import Payment, Plan, SubscriptionStatus
from app.modules.billing.service import live_status
from app.modules.business.models import Business
from app.modules.support.models import Ticket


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
    start: date
    end: date
    unit: Unit
    points: list[TrendPoint]
    current: PeriodTotals
    previous: PeriodTotals
    plans: list[PlanMix]


def _count(period: Period, days: Iterable[date]) -> Counter[int]:
    counts: Counter[int] = Counter()
    for day in days:
        if (index := period.bucket(day)) is not None:
            counts[index] += 1
    return counts


async def platform_trends(
    session: AsyncSession, start: date | None, end: date | None, now: datetime | None = None
) -> PlatformTrends:
    now = now or datetime.now(UTC)
    period = make_period(start, end, now.date())
    utc = zone("UTC")
    after = since(period, utc)

    def day(value: datetime | date) -> date:
        return local_day(value, utc)

    signup_days = [
        day(d) for d in await session.scalars(select(Business.created_at).where(Business.created_at >= after))
    ]
    payments = [
        (day(d), cents)
        for d, cents in (
            await session.execute(
                select(Payment.received_on, Payment.amount_cents).where(
                    Payment.received_on >= period.prev_start
                )
            )
        ).all()
    ]
    opened_days = [
        day(d) for d in await session.scalars(select(Ticket.created_at).where(Ticket.created_at >= after))
    ]
    closed_days = [
        day(d)
        for d in await session.scalars(
            select(Ticket.closed_at).where(Ticket.closed_at.is_not(None), Ticket.closed_at >= after)
        )
        if d is not None
    ]
    logins = (
        await session.execute(
            select(User.business_id, RefreshToken.created_at)
            .join(User, User.id == RefreshToken.user_id)
            .where(RefreshToken.created_at >= after)
        )
    ).all()

    signups = _count(period, signup_days)
    opened = _count(period, opened_days)
    closed = _count(period, closed_days)
    collected: Counter[int] = Counter()
    for d, cents in payments:
        if (index := period.bucket(d)) is not None:
            collected[index] += cents
    active: dict[int, set[object]] = {}
    for business_id, created in logins:
        if business_id is not None and (index := period.bucket(day(created))) is not None:
            active.setdefault(index, set()).add(business_id)

    points = [
        TrendPoint(
            start=bucket_start,
            label=period.label(i),
            signups=signups[i],
            active_shops=len(active.get(i, ())),
            collected_cents=collected[i],
            tickets_opened=opened[i],
            tickets_closed=closed[i],
        )
        for i, bucket_start in enumerate(period.starts)
    ]

    def before(days: Iterable[date]) -> int:
        return sum(1 for d in days if period.in_previous(d))

    previous = PeriodTotals(
        signups=before(signup_days),
        collected_cents=sum(c for d, c in payments if period.in_previous(d)),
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
    status_now = live_status(datetime.now(UTC))  # an ended trial is not "on trial"
    rows = (
        await session.execute(
            select(Plan.name, Plan.price_monthly_cents, status_now, func.count(Business.id))
            .join(Plan, Plan.id == Business.plan_id)
            .where(Business.is_active)
            .group_by(Plan.name, Plan.price_monthly_cents, Plan.sort_order, status_now)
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
        start=period.start,
        end=period.end,
        unit=period.unit,
        points=points,
        current=current,
        previous=previous,
        plans=list(plans.values()),
    )
