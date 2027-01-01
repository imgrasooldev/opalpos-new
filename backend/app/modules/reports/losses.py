"""The loss report: stock that went without a sale, from the reasons people gave when they took it off."""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.periods import day_bounds, local_day, make_period, zone
from app.modules.auth.models import User
from app.modules.business.models import Branch, Business
from app.modules.catalog.models import Category, Product, Variant
from app.modules.inventory.models import StockMovement
from app.modules.inventory.service import COUNTS, LOSSES, variant_name
from app.modules.reports.schemas import (
    CountDifferences,
    LossGroup,
    LossItem,
    LossPoint,
    LossReasonRow,
    LossReport,
    LossSum,
)
from app.modules.reports.service import NO_CATEGORY, ZERO, _money, may_see


@dataclass
class _Acc:
    times: int = 0
    units: Decimal = ZERO
    cost: Decimal = ZERO
    retail: Decimal = ZERO
    without_cost: Decimal = ZERO
    reasons: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: ZERO))

    def add(self, reason: str, units: Decimal, cost: Decimal | None, price: Decimal) -> None:
        self.times += 1
        self.units += units
        self.retail += units * price
        self.reasons[reason] += units
        if cost is None:
            self.without_cost += units
        else:
            self.cost += units * cost

    def values(self, show_cost: bool) -> dict[str, Any]:
        return {
            "times": self.times,
            "units": self.units,
            "cost": _money(self.cost) if show_cost else None,
            "retail": _money(self.retail),
            "units_without_cost": self.without_cost if show_cost else None,
        }


async def loss_report(
    session: AsyncSession, user: User, start: date | None, end: date | None, branch_id: uuid.UUID | None
) -> LossReport:
    show_cost, branches = await may_see(session, user, branch_id)
    business = await session.get(Business, user.business_id)
    tz_name = business.timezone if business else "UTC"
    tz = zone(tz_name)
    period = make_period(start, end, datetime.now(UTC).astimezone(tz).date())
    low, high = day_bounds(period.prev_start, period.end, tz)
    assert low and high
    query = (
        select(
            StockMovement.created_at,
            StockMovement.reason,
            StockMovement.change,
            # Written down before costs were kept with it: today's cost.
            func.coalesce(StockMovement.unit_cost, Variant.cost),
            StockMovement.branch_id,
            StockMovement.user_id,
            Variant.id,
            Variant.price,
            Variant.option_values,
            Variant.sku,
            Product.name,
            Category.id,
            Category.name,
        )
        .join(Variant, Variant.id == StockMovement.variant_id)
        .join(Product, Product.id == Variant.product_id)
        .outerjoin(Category, Category.id == Product.category_id)
        .where(
            StockMovement.business_id == user.business_id,
            StockMovement.created_at >= low.astimezone(UTC),
            StockMovement.created_at < high.astimezone(UTC),
            StockMovement.reason.in_((*LOSSES, *COUNTS)),
            StockMovement.change != 0,
        )
    )
    if branches:
        query = query.where(StockMovement.branch_id.in_(branches))

    current, previous, missing, found = _Acc(), _Acc(), _Acc(), _Acc()
    by_reason: dict[str, _Acc] = defaultdict(_Acc)
    by_point: dict[int, _Acc] = defaultdict(_Acc)
    by_category: dict[uuid.UUID | None, _Acc] = defaultdict(_Acc)
    by_branch: dict[uuid.UUID, _Acc] = defaultdict(_Acc)
    by_staff: dict[uuid.UUID | None, _Acc] = defaultdict(_Acc)
    by_item: dict[uuid.UUID, _Acc] = defaultdict(_Acc)
    about: dict[uuid.UUID, dict[str, Any]] = {}
    categories: dict[uuid.UUID | None, str] = {None: NO_CATEGORY}
    for row in await session.execute(query):
        at, reason, change, cost, branch, person, variant_id, price, options, sku, product, cat_id, cat = row
        units = -Decimal(change)
        index = period.bucket(local_day(at, tz))
        if reason in COUNTS:
            if index is not None:
                (missing if units > 0 else found).add(reason, abs(units), cost, price)
            continue
        if index is None:
            previous.add(reason, units, cost, price)
            continue
        categories[cat_id] = cat or NO_CATEGORY
        if variant_id not in about:
            option = variant_name(list(options or []))
            about[variant_id] = {
                "name": f"{product} · {option}" if option else product,
                "sku": sku,
                "category": cat or NO_CATEGORY,
            }
        for acc in (
            current,
            by_reason[reason],
            by_point[index],
            by_category[cat_id],
            by_branch[branch],
            by_staff[person],
            by_item[variant_id],
        ):
            acc.add(reason, units, cost, price)

    branch_names: dict[uuid.UUID, str] = {
        row[0]: row[1]
        for row in await session.execute(select(Branch.id, Branch.name).where(Branch.id.in_(by_branch)))
    }
    people: dict[uuid.UUID, str] = {
        row[0]: row[1]
        for row in await session.execute(
            select(User.id, User.name).where(User.id.in_([p for p in by_staff if p]))
        )
    }

    def most_first(row: LossGroup | LossItem) -> tuple[Decimal, Decimal, str]:
        return (-(row.cost or ZERO), -row.retail, row.name)

    def groups(rows: dict[Any, _Acc], names: dict[Any, str], unknown: str) -> list[LossGroup]:
        made = [
            LossGroup(id=key, name=names.get(key, unknown), **acc.values(show_cost))
            for key, acc in rows.items()
        ]
        return sorted(made, key=most_first)

    return LossReport(
        start=period.start,
        end=period.end,
        unit=period.unit,
        timezone=tz_name,
        branch_id=branch_id,
        show_cost=show_cost,
        current=LossSum(**current.values(show_cost)),
        previous=LossSum(**previous.values(show_cost)),
        reasons=[LossReasonRow(reason=r, **by_reason[r].values(show_cost)) for r in LOSSES],
        counts=CountDifferences(
            missing=LossSum(**missing.values(show_cost)), found=LossSum(**found.values(show_cost))
        ),
        points=[
            LossPoint(
                start=first,
                label=period.label(i),
                units=by_point[i].units,
                cost=_money(by_point[i].cost) if show_cost else None,
                retail=_money(by_point[i].retail),
            )
            for i, first in enumerate(period.starts)
        ],
        categories=groups(by_category, categories, NO_CATEGORY),
        locations=groups(by_branch, branch_names, "Location"),
        staff=groups(by_staff, people, "Former staff"),
        items=sorted(
            (
                LossItem(variant_id=key, **about[key], reasons=dict(acc.reasons), **acc.values(show_cost))
                for key, acc in by_item.items()
            ),
            key=most_first,
        ),
    )
