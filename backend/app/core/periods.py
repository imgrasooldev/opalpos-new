"""Date ranges for dashboard charts: the buckets (days, weeks or months) and the period just before."""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Query
from pydantic import AfterValidator

from app.core.errors import AppError

Unit = Literal["day", "week", "month"]
MAX_DAYS = 732

EARLIEST = date(2000, 1, 1)
LATEST = date(2100, 12, 31)


def _in_range(value: date | None) -> date | None:
    """Dates far in the past or future break the date maths (and mean nothing here)."""
    if value is not None and not EARLIEST <= value <= LATEST:
        raise ValueError("Pick a date between 2000 and 2100")
    return value


SafeDate = Annotated[date | None, AfterValidator(_in_range)]
FromParam = Annotated[
    SafeDate, Query(alias="from", description="First day (YYYY-MM-DD). Default: 29 days ago")
]
ToParam = Annotated[SafeDate, Query(alias="to", description="Last day (YYYY-MM-DD). Default: today")]


@dataclass(frozen=True)
class Period:
    start: date
    end: date
    unit: Unit
    starts: list[date]
    prev_start: date
    prev_end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def bucket(self, day: date) -> int | None:
        """Index of the bucket the day falls in, or None outside the period."""
        if day < self.start or day > self.end:
            return None
        return bisect_right(self.starts, day) - 1

    def in_previous(self, day: date) -> bool:
        return self.prev_start <= day <= self.prev_end

    def label(self, index: int) -> str:
        start = self.starts[index]
        if self.unit == "month":
            return start.strftime("%b %y") if start.month == 1 or index == 0 else start.strftime("%b")
        return f"{start.strftime('%b')} {start.day}"


def make_period(start: date | None, end: date | None, today: date) -> Period:
    end = end or today
    start = start or end - timedelta(days=29)
    if start > end:
        raise AppError(422, "bad_range", "The start date must be on or before the end date.")
    days = (end - start).days + 1
    if days > MAX_DAYS:
        raise AppError(422, "range_too_long", "Pick a range of two years or less.")
    unit: Unit = "day" if days <= 31 else "week" if days <= 120 else "month"
    starts = [start]
    while True:
        last = starts[-1]
        if unit == "day":
            nxt = last + timedelta(days=1)
        elif unit == "week":
            nxt = last + timedelta(days=7 - last.weekday())
        else:
            nxt = date(last.year + (last.month == 12), last.month % 12 + 1, 1)
        if nxt > end:
            break
        starts.append(nxt)
    prev_end = start - timedelta(days=1)
    return Period(start, end, unit, starts, prev_end - timedelta(days=days - 1), prev_end)


def zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or "UTC")
    except ZoneInfoNotFoundError, ValueError:
        return ZoneInfo("UTC")


def local_day(value: datetime | date, tz: ZoneInfo) -> date:
    """The calendar day of a stored time, in the shop's (or UTC) time zone."""
    if isinstance(value, datetime):
        aware = value if value.tzinfo else value.replace(tzinfo=UTC)
        return aware.astimezone(tz).date()
    return value


def since(period: Period, tz: ZoneInfo) -> datetime:
    """Start of the previous period as an aware time, for WHERE created_at >= ...  (a day early for zones)."""
    return datetime.combine(period.prev_start - timedelta(days=1), datetime.min.time(), tzinfo=tz)


def day_bounds(
    start: date | None, end: date | None, tz: ZoneInfo | None = None
) -> tuple[datetime | None, datetime | None]:
    """[start, end] as times for a WHERE on a timestamp: from the start of `start` to before the day after `end`."""
    tz = tz or ZoneInfo("UTC")
    if start and end and start > end:
        raise AppError(422, "bad_range", "The start date must be on or before the end date.")
    low = datetime.combine(start, datetime.min.time(), tzinfo=tz) if start else None
    high = datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=tz) if end else None
    return low, high
