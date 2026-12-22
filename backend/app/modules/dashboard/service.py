"""The shop dashboard: trends from one day to another, each part only for people allowed to see it."""

from collections import Counter
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.periods import Unit, local_day, make_period, since, zone
from app.modules.auth.models import User
from app.modules.business.models import Business
from app.modules.customers.models import Customer
from app.modules.inventory.models import StockMovement
from app.modules.registers.models import DrawerSession, TimeEntry
from app.modules.registers.service import branch_ids_of
from app.modules.reports.service import sales_report
from app.modules.team.permissions import permissions_of

IN_REASONS = ("received", "returned")
LOSS_REASONS = ("damaged", "theft", "lost")


class ShopPoint(BaseModel):
    start: date
    label: str
    net_sales: Decimal | None = None
    sales_count: int | None = None
    new_customers: int | None = None
    units_received: Decimal | None = None
    units_lost: Decimal | None = None
    hours_worked: float | None = None
    drawer_difference: Decimal | None = None
    drawers_closed: int | None = None


class ShopTotals(BaseModel):
    # Same money as Reports > Sales summary (gross - discounts - returns).
    net_sales: Decimal | None = None
    sales_count: int | None = None
    average_sale: Decimal | None = None
    new_customers: int | None = None
    units_received: Decimal | None = None
    units_lost: Decimal | None = None
    hours_worked: float | None = None
    drawer_difference: Decimal | None = None


class ShopDashboard(BaseModel):
    start: date
    end: date
    unit: Unit
    timezone: str
    points: list[ShopPoint]
    current: ShopTotals
    previous: ShopTotals


def _in_branches(column: Any, branch_ids: list[object]) -> list[Any]:
    """WHERE condition for people who work only at some locations (empty: every location)."""
    return [column.in_(branch_ids)] if branch_ids else []


async def shop_dashboard(
    session: AsyncSession, user: User, start: date | None, end: date | None, now: datetime | None = None
) -> ShopDashboard:
    business = await session.get(Business, user.business_id)
    tz_name = business.timezone if business else "UTC"
    tz = zone(tz_name)
    now = now or datetime.now(UTC)
    period = make_period(start, end, now.astimezone(tz).date())
    after = since(period, tz)
    allowed = set(await permissions_of(session, user))
    branches: list[object] = list(await branch_ids_of(session, user))
    size = len(period.starts)
    points = [ShopPoint(start=s, label=period.label(i)) for i, s in enumerate(period.starts)]
    current = ShopTotals()
    previous = ShopTotals()

    def day(value: datetime | date) -> date:
        return local_day(value, tz)

    if "reports.view" in allowed:
        report = await sales_report(session, user, period.start, period.end, None, now)
        for at, p in enumerate(report.points[:size]):
            points[at].net_sales = p.net
            points[at].sales_count = p.sales_count
        for mine, theirs in ((current, report.current), (previous, report.previous)):
            mine.net_sales = theirs.net
            mine.sales_count = theirs.sales_count
            mine.average_sale = theirs.average_sale

    if "customers.view" in allowed:
        days = [
            day(d)
            for d in await session.scalars(
                select(Customer.created_at).where(
                    Customer.business_id == user.business_id, Customer.created_at >= after
                )
            )
        ]
        counts: Counter[int] = Counter(i for d in days if (i := period.bucket(d)) is not None)
        for i in range(size):
            points[i].new_customers = counts[i]
        current.new_customers = sum(counts.values())
        previous.new_customers = sum(1 for d in days if period.in_previous(d))

    if "inventory.view" in allowed:
        rows = (
            await session.execute(
                select(StockMovement.created_at, StockMovement.reason, StockMovement.change).where(
                    StockMovement.business_id == user.business_id,
                    StockMovement.created_at >= after,
                    StockMovement.reason.in_(IN_REASONS + LOSS_REASONS),
                    *_in_branches(StockMovement.branch_id, branches),
                )
            )
        ).all()
        got: dict[int, Decimal] = {}
        lost: dict[int, Decimal] = {}
        prev_got = prev_lost = Decimal(0)
        for created, reason, change in rows:
            d = day(created)
            amount = abs(Decimal(change))
            incoming = reason in IN_REASONS
            if (i := period.bucket(d)) is not None:
                target = got if incoming else lost
                target[i] = target.get(i, Decimal(0)) + amount
            elif period.in_previous(d):
                if incoming:
                    prev_got += amount
                else:
                    prev_lost += amount
        for i in range(size):
            points[i].units_received = got.get(i, Decimal(0))
            points[i].units_lost = lost.get(i, Decimal(0))
        current.units_received = sum(got.values(), Decimal(0))
        current.units_lost = sum(lost.values(), Decimal(0))
        previous.units_received = prev_got
        previous.units_lost = prev_lost

    if "timecards.view" in allowed:
        entries = (
            await session.execute(
                select(TimeEntry.clock_in, TimeEntry.clock_out).where(
                    TimeEntry.business_id == user.business_id,
                    TimeEntry.clock_in >= after,
                    *_in_branches(TimeEntry.branch_id, branches),
                )
            )
        ).all()
        hours: dict[int, float] = {}
        prev_hours = 0.0
        for clock_in, clock_out in entries:
            begin = clock_in if clock_in.tzinfo else clock_in.replace(tzinfo=UTC)
            finish = clock_out or now
            finish = finish if finish.tzinfo else finish.replace(tzinfo=UTC)
            worked = max(0.0, (finish - begin).total_seconds() / 3600)
            d = day(begin)
            if (i := period.bucket(d)) is not None:
                hours[i] = hours.get(i, 0.0) + worked
            elif period.in_previous(d):
                prev_hours += worked
        for i in range(size):
            points[i].hours_worked = round(hours.get(i, 0.0), 2)
        current.hours_worked = round(sum(hours.values()), 2)
        previous.hours_worked = round(prev_hours, 2)

    if "registers.view" in allowed:
        sessions = (
            await session.execute(
                select(
                    DrawerSession.closed_at, DrawerSession.expected_cash, DrawerSession.counted_cash
                ).where(
                    DrawerSession.business_id == user.business_id,
                    DrawerSession.closed_at.is_not(None),
                    DrawerSession.closed_at >= after,
                    *_in_branches(DrawerSession.branch_id, branches),
                )
            )
        ).all()
        diff: dict[int, Decimal] = {}
        closed: Counter[int] = Counter()
        prev_diff = Decimal(0)
        for closed_at, expected, counted in sessions:
            if closed_at is None:
                continue
            # Ended overnight and not counted yet: no difference to show.
            gap = Decimal(0) if counted is None else counted - (expected or Decimal(0))
            d = day(closed_at)
            if (i := period.bucket(d)) is not None:
                diff[i] = diff.get(i, Decimal(0)) + gap
                closed[i] += 1
            elif period.in_previous(d):
                prev_diff += gap
        for i in range(size):
            points[i].drawer_difference = diff.get(i, Decimal(0))
            points[i].drawers_closed = closed[i]
        current.drawer_difference = sum(diff.values(), Decimal(0))
        previous.drawer_difference = prev_diff

    return ShopDashboard(
        start=period.start,
        end=period.end,
        unit=period.unit,
        timezone=tz_name,
        points=points,
        current=current,
        previous=previous,
    )
