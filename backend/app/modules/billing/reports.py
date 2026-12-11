"""SaaS admin reports: MRR, churn and trial conversion by month, built by replaying subscription events."""

import io
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.csvsafe import SafeWriter
from app.core.errors import AppError
from app.modules.auth.models import Role, User
from app.modules.billing.history import PAYING
from app.modules.billing.models import Plan, SubscriptionEvent, SubscriptionStatus
from app.modules.billing.schemas import PlanShare, ReportMonth, ReportOut, ReportSummary
from app.modules.billing.service import as_utc
from app.modules.business.models import Business


def _month_starts(months: int, now: datetime) -> list[datetime]:
    """First moment of each of the last `months` calendar months (UTC), oldest first, this month last."""
    year, month = now.year, now.month
    starts = []
    for _ in range(months):
        starts.append(datetime(year, month, 1, tzinfo=UTC))
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return starts[::-1]


def _months_between(start: date, end: date, now: datetime) -> list[datetime]:
    """First moment (UTC) of every calendar month from `start`'s month to `end`'s (not past this month)."""
    last = min(end, now.date())
    if start > last:
        raise AppError(422, "bad_range", "The start date must be on or before the end date.")
    starts = [datetime(start.year, start.month, 1, tzinfo=UTC)]
    while (starts[-1].year, starts[-1].month) < (last.year, last.month):
        starts.append(_next_month(starts[-1]))
    if len(starts) > MAX_MONTHS:
        raise AppError(422, "range_too_long", f"Pick {MAX_MONTHS} months or less.")
    return starts


MAX_MONTHS = 36


def _next_month(start: datetime) -> datetime:
    return (
        datetime(start.year + 1, 1, 1, tzinfo=UTC)
        if start.month == 12
        else start.replace(month=start.month + 1)
    )


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


async def build_report(
    session: AsyncSession,
    months: int = 12,
    now: datetime | None = None,
    *,
    start: date | None = None,
    end: date | None = None,
) -> ReportOut:
    """The last `months` months, or every month that `start`..`end` touches."""
    now = now or datetime.now(UTC)
    starts = _months_between(start, end or now.date(), now) if start else _month_starts(months, now)
    events = list(await session.scalars(select(SubscriptionEvent).order_by(SubscriptionEvent.created_at)))

    mrr: dict[uuid.UUID, int] = {}  # each shop's MRR as the replay goes along
    seen: set[uuid.UUID] = set()
    rows: list[ReportMonth] = []
    index = 0

    def apply_until(moment: datetime) -> list[SubscriptionEvent]:
        nonlocal index
        applied = []
        while index < len(events) and (as_utc(events[index].created_at) or now) < moment:
            event = events[index]
            mrr[event.business_id] = event.mrr_after_cents
            applied.append(event)
            index += 1
        return applied

    apply_until(starts[0])
    seen.update(e.business_id for e in events[:index])
    for start in starts:
        end = min(_next_month(start), now)
        mrr_start = sum(mrr.values())
        paying_start = sum(1 for value in mrr.values() if value > 0)
        moves: dict[str, int] = defaultdict(int)
        counts: dict[str, int] = defaultdict(int)
        signups = 0
        for event in apply_until(end):
            if event.business_id not in seen:
                seen.add(event.business_id)
                signups += 1
            counts[event.kind] += 1
            delta = event.mrr_after_cents - event.mrr_before_cents
            if event.kind in ("new", "converted"):
                moves["new"] += delta
            elif event.kind == "reactivated":
                moves["reactivation"] += delta
            elif event.kind == "churned":
                moves["churned"] += -delta
            elif delta > 0:
                moves["expansion"] += delta
            elif delta < 0:
                moves["contraction"] += -delta
        mrr_end = sum(mrr.values())
        conversions = counts["converted"]
        trials_decided = conversions + counts["trial_ended"]
        rows.append(
            ReportMonth(
                month=f"{start:%Y-%m}",
                mrr_start_cents=mrr_start,
                mrr_end_cents=mrr_end,
                new_cents=moves["new"],
                expansion_cents=moves["expansion"],
                contraction_cents=moves["contraction"],
                churned_cents=moves["churned"],
                reactivation_cents=moves["reactivation"],
                signups=signups,
                conversions=conversions,
                trials_ended=counts["trial_ended"],
                churned_shops=counts["churned"],
                paying_start=paying_start,
                paying_end=sum(1 for value in mrr.values() if value > 0),
                churn_rate=_rate(counts["churned"], paying_start),
                conversion_rate=_rate(conversions, trials_decided),
            )
        )

    summary = await _summary(session, rows)
    return ReportOut(generated_at=now, summary=summary, months=rows, plans=await _plan_shares(session))


async def _current_mrr(session: AsyncSession) -> tuple[int, int]:
    total, paying = (
        await session.execute(
            select(func.coalesce(func.sum(Plan.price_monthly_cents), 0), func.count(Business.id))
            .select_from(Business)
            .join(Plan, Plan.id == Business.plan_id)
            .where(Business.is_active, Business.subscription_status.in_(list(PAYING)))
        )
    ).one()
    return int(total or 0), int(paying or 0)


async def _summary(session: AsyncSession, rows: list[ReportMonth]) -> ReportSummary:
    mrr, paying = await _current_mrr(session)
    trialing = await session.scalar(
        select(func.count(Business.id)).where(Business.subscription_status == SubscriptionStatus.Trialing)
    )
    last = rows[-2] if len(rows) >= 2 else None  # the last full month
    return ReportSummary(
        mrr_cents=mrr,
        arr_cents=mrr * 12,
        paying_shops=paying,
        trialing_shops=trialing or 0,
        arpa_cents=round(mrr / paying) if paying else 0,
        last_month=last.month if last else None,
        churn_rate_last_month=last.churn_rate if last else None,
        conversion_rate_last_month=last.conversion_rate if last else None,
    )


async def _plan_shares(session: AsyncSession) -> list[PlanShare]:
    result = await session.execute(
        select(Plan.id, Plan.name, Plan.price_monthly_cents, func.count(Business.id))
        .select_from(Plan)
        .outerjoin(
            Business,
            (Business.plan_id == Plan.id)
            & Business.is_active
            & Business.subscription_status.in_(list(PAYING)),
        )
        .group_by(Plan.id, Plan.name, Plan.price_monthly_cents, Plan.sort_order)
        .order_by(Plan.sort_order, Plan.price_monthly_cents)
    )
    return [
        PlanShare(
            plan_id=plan_id,
            name=name,
            price_monthly_cents=price,
            paying_shops=count,
            mrr_cents=price * count,
        )
        for plan_id, name, price, count in result.all()
    ]


def _dollars(cents: int) -> str:
    return f"{cents / 100:.2f}"


def _percent(rate: float | None) -> str:
    return "" if rate is None else f"{rate * 100:.1f}"


def months_csv(report: ReportOut) -> str:
    out = io.StringIO()
    writer = SafeWriter(out)
    writer.writerow(
        [
            "Month",
            "MRR start ($)",
            "New ($)",
            "Expansion ($)",
            "Contraction ($)",
            "Churned ($)",
            "Reactivation ($)",
            "MRR end ($)",
            "Sign-ups",
            "Trials converted",
            "Trials ended unpaid",
            "Trial conversion (%)",
            "Paying shops start",
            "Churned shops",
            "Churn (%)",
            "Paying shops end",
        ]
    )
    for m in report.months:
        writer.writerow(
            [
                m.month,
                _dollars(m.mrr_start_cents),
                _dollars(m.new_cents),
                _dollars(m.expansion_cents),
                _dollars(m.contraction_cents),
                _dollars(m.churned_cents),
                _dollars(m.reactivation_cents),
                _dollars(m.mrr_end_cents),
                m.signups,
                m.conversions,
                m.trials_ended,
                _percent(m.conversion_rate),
                m.paying_start,
                m.churned_shops,
                _percent(m.churn_rate),
                m.paying_end,
            ]
        )
    return out.getvalue()


async def shops_csv(session: AsyncSession) -> str:
    owners = dict(
        (
            await session.execute(
                select(User.business_id, func.min(User.email))
                .where(User.role == Role.Owner)
                .group_by(User.business_id)
            )
        ).all()
    )
    plans = {p.id: p for p in await session.scalars(select(Plan))}
    out = io.StringIO()
    writer = SafeWriter(out)
    writer.writerow(
        [
            "Shop",
            "Owner email",
            "Plan",
            "Status",
            "Suspended",
            "MRR ($)",
            "Signed up (UTC)",
            "Trial ends (UTC)",
        ]
    )
    for business in await session.scalars(select(Business).order_by(Business.created_at)):
        plan = plans.get(business.plan_id) if business.plan_id else None
        paying = business.is_active and business.subscription_status in PAYING and plan is not None
        writer.writerow(
            [
                business.name,
                owners.get(business.id) or "",
                plan.name if plan else "",
                business.subscription_status,
                "yes" if not business.is_active else "no",
                _dollars(plan.price_monthly_cents if paying and plan else 0),
                f"{as_utc(business.created_at):%Y-%m-%d %H:%M}",
                f"{as_utc(business.trial_ends_at):%Y-%m-%d}" if business.trial_ends_at else "",
            ]
        )
    return out.getvalue()
