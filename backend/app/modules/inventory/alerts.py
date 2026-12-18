"""Stock alerts: items that just ran out (hourly) and a morning summary per location (bell, and email).

The summary counts, per location: out of stock (stocked there before, now at or below 0), low (above 0 but
at or below the reorder point), batches expiring within the shop's warning days, and batches already expired.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.periods import zone
from app.modules.auth.models import User
from app.modules.business.models import Branch, Business
from app.modules.catalog.models import Product, Variant
from app.modules.inventory.models import StockLevel, StockLot, StockMovement
from app.modules.inventory.schemas import StockAlerts
from app.modules.notifications.service import Outbox, notify_users
from app.modules.registers.service import branch_ids_of, works_at
from app.modules.team.permissions import permissions_of

DIGEST_HOUR = 7  # local time; the summary goes out at the first run from then on
NAMES_SHOWN = 5


@dataclass
class Counts:
    out: int = 0
    low: int = 0
    expiring: int = 0
    expired: int = 0

    def any(self) -> bool:
        return bool(self.out or self.low or self.expiring or self.expired)

    def __iadd__(self, other: Counts) -> Counts:
        self.out += other.out
        self.low += other.low
        self.expiring += other.expiring
        self.expired += other.expired
        return self


def _tracked() -> list[ColumnElement[bool]]:
    return [Variant.is_active.is_(True), Product.is_active.is_(True), Product.track_stock.is_(True)]


async def counts_at(
    session: AsyncSession, business_id: uuid.UUID, branch_id: uuid.UUID, today: date, warn_days: int
) -> Counts:
    point = func.coalesce(StockLevel.reorder_point, Variant.reorder_point)
    levels = (
        select(StockLevel.quantity, point.label("point"))
        .join(Variant, Variant.id == StockLevel.variant_id)
        .join(Product, Product.id == Variant.product_id)
        .where(StockLevel.business_id == business_id, StockLevel.branch_id == branch_id, *_tracked())
        .subquery()
    )
    out = await session.scalar(select(func.count()).select_from(levels).where(levels.c.quantity <= 0)) or 0
    low = (
        await session.scalar(
            select(func.count())
            .select_from(levels)
            .where(levels.c.quantity > 0, levels.c.point.is_not(None), levels.c.quantity <= levels.c.point)
        )
        or 0
    )
    lots = (
        select(StockLot.expires_on)
        .join(Variant, Variant.id == StockLot.variant_id)
        .join(Product, Product.id == Variant.product_id)
        .where(StockLot.business_id == business_id, StockLot.branch_id == branch_id, StockLot.quantity > 0)
        .where(*_tracked())
        .subquery()
    )
    expired = (
        await session.scalar(select(func.count()).select_from(lots).where(lots.c.expires_on < today)) or 0
    )
    expiring = (
        await session.scalar(
            select(func.count())
            .select_from(lots)
            .where(lots.c.expires_on >= today, lots.c.expires_on <= today + timedelta(days=warn_days))
        )
        or 0
    )
    return Counts(out=out, low=low, expiring=expiring, expired=expired)


async def for_dashboard(session: AsyncSession, user: User) -> StockAlerts:
    business = await session.get(Business, user.business_id)
    assert business is not None
    today = datetime.now(zone(business.timezone)).date()
    mine = await branch_ids_of(session, user)
    query = select(Branch.id).where(Branch.business_id == user.business_id, Branch.is_active)
    if mine:
        query = query.where(Branch.id.in_(mine))
    total = Counts()
    for branch_id in await session.scalars(query):
        total += await counts_at(session, user.business_id, branch_id, today, business.expiry_warn_days)
    return StockAlerts(
        out_of_stock=total.out,
        low_stock=total.low,
        expiring_soon=total.expiring,
        expired=total.expired,
        warn_days=business.expiry_warn_days,
    )


async def _people(
    session: AsyncSession, business_id: uuid.UUID, branch_id: uuid.UUID
) -> tuple[list[User], list[User]]:
    """Who sees stock at this location (bell), and who adjusts or orders it (email)."""
    see: list[User] = []
    edit: list[User] = []
    for user in await session.scalars(select(User).where(User.business_id == business_id, User.is_active)):
        if not await works_at(session, user, branch_id):
            continue
        allowed = set(await permissions_of(session, user))
        if "inventory.view" in allowed:
            see.append(user)
            if allowed & {"inventory.adjust", "purchases.order"}:
                edit.append(user)
    return see, edit


def _summary(counts: Counts, warn_days: int) -> str:
    parts = []
    if counts.out:
        parts.append(f"{counts.out} out of stock")
    if counts.low:
        parts.append(f"{counts.low} low")
    if counts.expiring:
        parts.append(f"{counts.expiring} expiring within {warn_days} days")
    if counts.expired:
        parts.append(f"{counts.expired} expired")
    return ", ".join(parts)


async def _ran_out(
    session: AsyncSession, business: Business, start: datetime, end: datetime, outbox: Outbox
) -> int:
    rows = (
        await session.execute(
            select(StockMovement.branch_id, Product.name, Variant.option_values)
            .join(Variant, Variant.id == StockMovement.variant_id)
            .join(Product, Product.id == Variant.product_id)
            .where(
                StockMovement.business_id == business.id,
                StockMovement.created_at >= start,
                StockMovement.created_at < end,
                StockMovement.quantity_after <= 0,
                StockMovement.quantity_after - StockMovement.change > 0,
                *_tracked(),
            )
            .order_by(StockMovement.created_at)
        )
    ).all()
    by_branch: dict[uuid.UUID, list[str]] = {}
    for branch_id, product, values in rows:
        name = product + (f" ({' / '.join(values)})" if values else "")
        names = by_branch.setdefault(branch_id, [])
        if name not in names:
            names.append(name)
    sent = 0
    for branch_id, names in by_branch.items():
        branch = await session.get(Branch, branch_id)
        if branch is None or not branch.is_active:
            continue
        see, _ = await _people(session, business.id, branch_id)
        shown = ", ".join(names[:NAMES_SHOWN]) + (
            f" and {len(names) - NAMES_SHOWN} more" if len(names) > NAMES_SHOWN else ""
        )
        sent += await notify_users(
            session,
            see,
            kind="stock_out",
            level="warning",
            title=f"{branch.name}: {len(names)} item{'s' if len(names) != 1 else ''} just ran out",
            body=shown,
            link=f"/inventory?branch={branch_id}&status=out",
            key=f"stock-out:{branch_id}:{start.isoformat()}",
            outbox=outbox,
        )
    return sent


async def _digest(session: AsyncSession, business: Business, today: date, outbox: Outbox) -> int:
    sent = 0
    for branch in await session.scalars(
        select(Branch).where(Branch.business_id == business.id, Branch.is_active).order_by(Branch.name)
    ):
        counts = await counts_at(session, business.id, branch.id, today, business.expiry_warn_days)
        if not counts.any():
            continue
        see, edit = await _people(session, business.id, branch.id)
        only_expiry = not counts.out and not counts.low
        title = f"{branch.name}: {_summary(counts, business.expiry_warn_days)}"
        body = "Today's stock check. Open the list to reorder or write off expired stock."
        link = "/inventory/expiry" if only_expiry else f"/inventory?branch={branch.id}&status=low"
        level = "warning" if counts.out or counts.expired else "info"
        key = f"stock-digest:{branch.id}:{today.isoformat()}"
        emailed = {u.id for u in edit} if business.stock_alert_email else set()
        for group, email in (
            ([u for u in see if u.id in emailed], True),
            ([u for u in see if u.id not in emailed], False),
        ):
            sent += await notify_users(
                session,
                group,
                kind="stock_digest",
                level=level,
                title=title,
                body=body,
                link=link,
                key=key,
                email=email,
                outbox=outbox,
            )
    return sent


async def run(session: AsyncSession, now: datetime | None = None) -> str:
    """Hourly: bells for items that ran out in the last full hour; the morning summary once a day."""
    now = now or datetime.now(UTC)
    end = now.replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(hours=1)
    outbox = Outbox()
    out = digest = 0
    businesses = await session.scalars(
        select(Business).where(Business.is_active, Business.delete_after.is_(None))
    )
    for business in businesses:
        local = now.astimezone(zone(business.timezone))
        out += await _ran_out(session, business, start, end, outbox)
        if local.hour >= DIGEST_HOUR:
            digest += await _digest(session, business, local.date(), outbox)
    await session.commit()
    await outbox.send()
    return f"{out} ran-out alert(s), {digest} morning summary alert(s)"
