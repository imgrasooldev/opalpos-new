"""The sales report: what was sold, paid and earned between two days, the way Square / Lightspeed lay it out.
And the loss report: stock that was damaged, stolen, lost or expired."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.core.periods import Unit


class Totals(BaseModel):
    # Price x quantity before any discount.
    gross: Decimal = Decimal(0)
    discounts: Decimal = Decimal(0)
    # What came back on returns (before tax).
    returns: Decimal = Decimal(0)
    # gross - discounts - returns.
    net: Decimal = Decimal(0)
    # Tax added on sales less tax given back on returns.
    tax: Decimal = Decimal(0)
    tips: Decimal = Decimal(0)
    rounding: Decimal = Decimal(0)
    # Items sold for someone else (not revenue), less returns: not in net, but in the money taken in.
    non_revenue: Decimal = Decimal(0)
    # Money taken in, less money given back: net + non_revenue + tax + tips + rounding.
    collected: Decimal = Decimal(0)
    # Only for people who may see costs.
    cost: Decimal | None = None
    profit: Decimal | None = None
    margin: Decimal | None = None
    # Sales of items with no cost saved: they count as pure profit, so the profit above is too high.
    without_cost: Decimal | None = None
    sales_count: int = 0
    returns_count: int = 0
    items_sold: Decimal = Decimal(0)
    average_sale: Decimal = Decimal(0)


class Point(BaseModel):
    start: date
    label: str
    net: Decimal = Decimal(0)
    # The same day, week or month one period earlier.
    before: Decimal = Decimal(0)
    sales_count: int = 0


class HourRow(BaseModel):
    hour: int
    net: Decimal = Decimal(0)
    sales_count: int = 0


class WeekdayRow(BaseModel):
    # 0 = Monday.
    weekday: int
    # How many of this weekday the period has, for an average.
    days: int
    net: Decimal = Decimal(0)
    sales_count: int = 0


class PaymentRow(BaseModel):
    name: str
    count: int = 0
    taken: Decimal = Decimal(0)
    refunded: Decimal = Decimal(0)
    net: Decimal = Decimal(0)


class TaxRow(BaseModel):
    name: str
    amount: Decimal = Decimal(0)


class GroupRow(BaseModel):
    """One category, staff member or location."""

    id: uuid.UUID | None = None
    name: str
    sales_count: int = 0
    quantity: Decimal = Decimal(0)
    gross: Decimal = Decimal(0)
    discounts: Decimal = Decimal(0)
    returns: Decimal = Decimal(0)
    net: Decimal = Decimal(0)
    cost: Decimal | None = None
    profit: Decimal | None = None


class ModifierRow(BaseModel):
    """What was added to items. Their money is already in the items' sales."""

    name: str
    quantity: Decimal = Decimal(0)
    # What it brought in before discounts, less returns.
    amount: Decimal = Decimal(0)


class ItemRow(BaseModel):
    variant_id: uuid.UUID | None = None
    name: str
    sku: str | None = None
    category: str
    sold: Decimal = Decimal(0)
    returned: Decimal = Decimal(0)
    gross: Decimal = Decimal(0)
    discounts: Decimal = Decimal(0)
    returns: Decimal = Decimal(0)
    net: Decimal = Decimal(0)
    cost: Decimal | None = None
    profit: Decimal | None = None


class SalesReport(BaseModel):
    start: date
    end: date
    unit: Unit
    timezone: str
    branch_id: uuid.UUID | None = None
    show_cost: bool
    current: Totals
    previous: Totals
    points: list[Point]
    hours: list[HourRow]
    weekdays: list[WeekdayRow]
    payments: list[PaymentRow]
    taxes: list[TaxRow]
    tax_refunded: Decimal = Decimal(0)
    categories: list[GroupRow]
    # Labels that are shown in reports. An item can have more than one, so they don't add up to the total.
    labels: list[GroupRow] = []
    modifiers: list[ModifierRow] = []
    items: list[ItemRow]
    staff: list[GroupRow]
    locations: list[GroupRow]


LossReason = Literal["damaged", "theft", "lost", "expired"]


class LossSum(BaseModel):
    times: int = 0  # how often it was written down
    units: Decimal = Decimal(0)
    # What the shop paid for it, as it was at that time. Null for people who can't see costs.
    cost: Decimal | None = None
    # What it would have sold for, at today's prices.
    retail: Decimal = Decimal(0)
    # Units with no cost saved: their money is missing in `cost`.
    units_without_cost: Decimal | None = None


class LossReasonRow(LossSum):
    reason: LossReason


class LossGroup(LossSum):
    """One category, location or person."""

    id: uuid.UUID | None = None
    name: str


class LossItem(LossSum):
    variant_id: uuid.UUID
    name: str
    sku: str | None = None
    category: str
    # Units per reason, only the reasons it has.
    reasons: dict[LossReason, Decimal]


class LossPoint(BaseModel):
    start: date
    label: str
    units: Decimal = Decimal(0)
    cost: Decimal | None = None
    retail: Decimal = Decimal(0)


class CountDifferences(BaseModel):
    """Counting found less or more than the system had. Nobody knows why, so it isn't in the losses."""

    missing: LossSum
    found: LossSum


class LossReport(BaseModel):
    start: date
    end: date
    unit: Unit
    timezone: str
    branch_id: uuid.UUID | None = None
    show_cost: bool
    current: LossSum
    previous: LossSum  # as many days, just before
    reasons: list[LossReasonRow]  # always all four
    counts: CountDifferences
    points: list[LossPoint]
    categories: list[LossGroup]
    locations: list[LossGroup]
    staff: list[LossGroup]  # who wrote it down, not who did it
    items: list[LossItem]
