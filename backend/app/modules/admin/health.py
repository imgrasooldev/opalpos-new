"""Shop health: how much each shop uses OpalPOS, and which ones look likely to leave.

Use comes from sign-in tokens (one at login and one every ~15 minutes of use), so it counts
real days of work. Sales are not in the score yet: the POS sales tables come later.
"""

import math
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import RefreshToken, User
from app.modules.billing.models import Invoice, InvoiceStatus, SubscriptionStatus
from app.modules.business.models import Business
from app.modules.support.models import Ticket, TicketStatus

Level = Literal["high", "medium", "healthy"]
WATCHED = (SubscriptionStatus.Trialing, SubscriptionStatus.Active, SubscriptionStatus.PastDue)
WINDOW_DAYS = 14


class ShopHealth(BaseModel):
    id: uuid.UUID
    name: str
    status: str
    score: int  # 0-100, higher is better
    level: Level
    reasons: list[str]  # why the score is low, most important first
    last_seen_at: datetime | None
    active_days: int  # days with any use in the last 14
    users_active: int  # people who used it in the last 7 days
    users_total: int
    open_tickets: int
    created_at: datetime


class HealthPage(BaseModel):
    items: list[ShopHealth]
    total: int
    page: int
    pages: int
    counts: dict[str, int]  # high / medium / healthy


def _aware(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value


def _day(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def score_shop(
    *,
    now: datetime,
    created_at: datetime,
    status: str,
    last_seen: datetime | None,
    active_days: int,
    users_active: int,
    users_total: int,
    open_tickets: int,
    overdue: bool,
    trial_ends_at: datetime | None,
) -> tuple[int, Level, list[str]]:
    reasons: list[str] = []
    score = 0
    age_days = (now - created_at).days

    if last_seen is None:
        reasons.append("Never used after sign-up" if age_days >= 2 else "New: not used yet")
    else:
        quiet = (now - last_seen).days
        score += 40 if quiet <= 1 else 32 if quiet <= 3 else 22 if quiet <= 7 else 10 if quiet <= 14 else 0
        if quiet > 7:
            reasons.append(f"No use for {quiet} days")

    score += round(30 * min(active_days, WINDOW_DAYS) / WINDOW_DAYS)
    if last_seen is not None and active_days <= 3 and age_days >= 7:
        reasons.append(f"Used on only {active_days} of the last {WINDOW_DAYS} days")

    if users_total:
        score += round(15 * users_active / users_total)
    if users_total <= 1 and age_days >= 7:
        reasons.append("Only the owner has an account")
    else:
        score += 15

    if status == SubscriptionStatus.PastDue or overdue:
        score -= 15
        reasons.append("Bill overdue")
    if status == SubscriptionStatus.Trialing and trial_ends_at is not None:
        left = (trial_ends_at - now).days
        if left <= 3 and score < 60:
            reasons.append(f"Trial ends in {max(left, 0)} days, little use")
    if open_tickets:
        score -= min(10, 5 * open_tickets)
        reasons.append(f"{open_tickets} open support ticket{'s' if open_tickets > 1 else ''}")

    score = max(0, min(100, score))
    level: Level = "high" if score < 40 else "medium" if score < 65 else "healthy"
    if level != "healthy" and not reasons and last_seen is not None:
        reasons.append(
            f"Last used {(now - last_seen).days} days ago; used on {active_days} of the last {WINDOW_DAYS} days"
        )
    return score, level, reasons


async def shop_health(session: AsyncSession) -> list[ShopHealth]:
    """Every trialing or paying shop, worst first."""
    now = datetime.now(UTC)
    window, week = now - timedelta(days=WINDOW_DAYS), now - timedelta(days=7)

    shops = (
        await session.scalars(
            select(Business).where(
                Business.is_active,
                Business.approved_at.is_not(None),
                Business.subscription_status.in_([s.value for s in WATCHED]),
            )
        )
    ).all()
    if not shops:
        return []

    last_seen = dict(
        (
            await session.execute(
                select(User.business_id, func.max(RefreshToken.created_at))
                .join(RefreshToken, RefreshToken.user_id == User.id)
                .group_by(User.business_id)
            )
        ).all()
    )
    days: dict[uuid.UUID, set[date]] = {}
    for business_id, used_at in await session.execute(
        select(User.business_id, RefreshToken.created_at)
        .join(RefreshToken, RefreshToken.user_id == User.id)
        .where(RefreshToken.created_at >= window)
    ):
        days.setdefault(business_id, set()).add(_day(used_at))
    users_active = dict(
        (
            await session.execute(
                select(User.business_id, func.count(func.distinct(User.id)))
                .join(RefreshToken, RefreshToken.user_id == User.id)
                .where(RefreshToken.created_at >= week)
                .group_by(User.business_id)
            )
        ).all()
    )
    users_total = dict(
        (
            await session.execute(
                select(User.business_id, func.count(User.id)).where(User.is_active).group_by(User.business_id)
            )
        ).all()
    )
    tickets = dict(
        (
            await session.execute(
                select(Ticket.business_id, func.count(Ticket.id))
                .where(Ticket.status != TicketStatus.Closed)
                .group_by(Ticket.business_id)
            )
        ).all()
    )
    overdue = set(
        await session.scalars(
            select(Invoice.business_id).where(
                Invoice.status == InvoiceStatus.Open, Invoice.due_on < now.date()
            )
        )
    )

    out: list[ShopHealth] = []
    for shop in shops:
        seen = _aware(last_seen.get(shop.id))
        created = _aware(shop.created_at) or now
        score, level, reasons = score_shop(
            now=now,
            created_at=created,
            status=shop.subscription_status,
            last_seen=seen,
            active_days=len(days.get(shop.id, ())),
            users_active=users_active.get(shop.id, 0),
            users_total=users_total.get(shop.id, 0),
            open_tickets=tickets.get(shop.id, 0),
            overdue=shop.id in overdue,
            trial_ends_at=_aware(shop.trial_ends_at),
        )
        out.append(
            ShopHealth(
                id=shop.id,
                name=shop.name,
                status=shop.subscription_status,
                score=score,
                level=level,
                reasons=reasons,
                last_seen_at=seen,
                active_days=len(days.get(shop.id, ())),
                users_active=users_active.get(shop.id, 0),
                users_total=users_total.get(shop.id, 0),
                open_tickets=tickets.get(shop.id, 0),
                created_at=created,
            )
        )
    out.sort(key=lambda h: (h.score, h.name.lower()))
    return out


HEALTH_SORTS: dict[str, Callable[[ShopHealth], Any]] = {
    "name": lambda h: h.name.lower(),
    "score": lambda h: h.score,
    "last_seen": lambda h: h.last_seen_at.timestamp() if h.last_seen_at else 0,
    "active_days": lambda h: h.active_days,
    "users": lambda h: h.users_active,
    "tickets": lambda h: h.open_tickets,
}


async def health_page(
    session: AsyncSession,
    *,
    level: Level | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 50,
    sort: str | None = None,
) -> HealthPage:
    everything = await shop_health(session)
    counts = {name: sum(1 for h in everything if h.level == name) for name in ("high", "medium", "healthy")}
    rows = [h for h in everything if (not level or h.level == level)]
    if q and q.strip():
        rows = [h for h in rows if q.strip().lower() in h.name.lower()]
    if sort and sort.lstrip("-") in HEALTH_SORTS:
        rows.sort(key=HEALTH_SORTS[sort.lstrip("-")], reverse=sort.startswith("-"))
    start = (page - 1) * page_size
    return HealthPage(
        items=rows[start : start + page_size],
        total=len(rows),
        page=page,
        pages=max(1, math.ceil(len(rows) / page_size)),
        counts=counts,
    )
