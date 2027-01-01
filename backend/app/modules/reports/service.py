"""The sales report, worked out from the sales and returns kept by the register (sales module).

Money follows Square's "Sales summary": gross sales, less discounts and returns, gives net sales;
tax, tips and cash rounding on top give what was collected. Each sale keeps its own prices and
costs, so the report never changes when item prices do.
"""

import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.periods import local_day, make_period, zone
from app.modules.auth.models import User
from app.modules.business.models import Branch, Business
from app.modules.catalog.models import Category, ItemLabel, Product, ProductLabel, Variant
from app.modules.registers.service import branch_ids_of
from app.modules.reports.schemas import (
    GroupRow,
    HourRow,
    ItemRow,
    ModifierRow,
    PaymentRow,
    Point,
    SalesReport,
    TaxRow,
    Totals,
    WeekdayRow,
)
from app.modules.sales.models import Sale, SaleLine, SalePayment
from app.modules.team.permissions import can

ZERO = Decimal(0)
CENT = Decimal("0.01")
NO_CATEGORY = "No category"


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class _Sum:
    """Money of one sale (or return) from its lines."""

    gross: Decimal = ZERO
    discounts: Decimal = ZERO
    net: Decimal = ZERO
    cost: Decimal = ZERO
    quantity: Decimal = ZERO
    without_cost: Decimal = ZERO
    other: Decimal = ZERO  # not revenue


@dataclass
class _Acc:
    """Running totals for a report row."""

    sales: int = 0
    returns_count: int = 0
    quantity: Decimal = ZERO
    gross: Decimal = ZERO
    discounts: Decimal = ZERO
    returns: Decimal = ZERO
    cost: Decimal = ZERO
    without_cost: Decimal = ZERO
    tax: Decimal = ZERO
    tips: Decimal = ZERO
    rounding: Decimal = ZERO
    other: Decimal = ZERO
    extra: dict[str, Any] = field(default_factory=dict)

    def add(self, kind: str, money: _Sum, *, restocked_cost: Decimal | None = None) -> None:
        if kind == "sale":
            self.sales += 1
            self.quantity += money.quantity
            self.gross += money.gross
            self.discounts += money.discounts
            self.cost += money.cost
            self.without_cost += money.without_cost
            self.other += money.other
        else:
            self.returns_count += 1
            self.returns += money.net
            self.other -= money.other
            self.cost -= money.cost if restocked_cost is None else restocked_cost

    @property
    def net(self) -> Decimal:
        return self.gross - self.discounts - self.returns


def _group(acc: _Acc, name: str, show_cost: bool, row_id: uuid.UUID | None = None) -> GroupRow:
    return GroupRow(
        id=row_id,
        name=name,
        sales_count=acc.sales,
        quantity=acc.quantity,
        gross=_money(acc.gross),
        discounts=_money(acc.discounts),
        returns=_money(acc.returns),
        net=_money(acc.net),
        cost=_money(acc.cost) if show_cost else None,
        profit=_money(acc.net - acc.cost) if show_cost else None,
    )


def _totals(acc: _Acc, show_cost: bool) -> Totals:
    net = acc.net
    collected = net + acc.other + acc.tax + acc.tips + acc.rounding
    margin = None
    if show_cost and net:
        margin = ((net - acc.cost) / net * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return Totals(
        gross=_money(acc.gross),
        discounts=_money(acc.discounts),
        returns=_money(acc.returns),
        net=_money(net),
        tax=_money(acc.tax),
        tips=_money(acc.tips),
        rounding=_money(acc.rounding),
        non_revenue=_money(acc.other),
        collected=_money(collected),
        cost=_money(acc.cost) if show_cost else None,
        profit=_money(net - acc.cost) if show_cost else None,
        margin=margin,
        without_cost=_money(acc.without_cost) if show_cost else None,
        sales_count=acc.sales,
        returns_count=acc.returns_count,
        items_sold=acc.quantity,
        average_sale=_money((acc.gross - acc.discounts) / acc.sales) if acc.sales else ZERO,
    )


async def _by_label(
    session: AsyncSession, business_id: uuid.UUID, items: dict[tuple[Any, ...], _Acc]
) -> dict[str, _Acc]:
    """The items' rows added up under each label that is shown in reports."""
    of: dict[uuid.UUID, list[str]] = {}
    for variant_id, name in await session.execute(
        select(Variant.id, ItemLabel.name)
        .join(ProductLabel, ProductLabel.product_id == Variant.product_id)
        .join(ItemLabel, ItemLabel.id == ProductLabel.label_id)
        .where(ItemLabel.business_id == business_id, ItemLabel.show_in_reports)
    ):
        of.setdefault(variant_id, []).append(name)
    found: dict[str, _Acc] = defaultdict(_Acc)
    for (variant_id, _), acc in items.items():
        for name in of.get(variant_id, []):
            total = found[name]
            total.sales += acc.sales
            total.quantity += acc.quantity
            total.gross += acc.gross
            total.discounts += acc.discounts
            total.returns += acc.returns
            total.cost += acc.cost
    return found


async def _modifiers(
    session: AsyncSession, where: list[Any], sale_ids: list[uuid.UUID]
) -> dict[str, ModifierRow]:
    period = set(sale_ids)
    found: dict[str, ModifierRow] = {}
    for sale_id, kind, quantity, added in await session.execute(
        select(SaleLine.sale_id, Sale.kind, SaleLine.quantity, SaleLine.modifiers)
        .join(Sale, Sale.id == SaleLine.sale_id)
        .where(*where, SaleLine.modifiers.is_not(None))
    ):
        if sale_id not in period:
            continue
        sign = 1 if kind == "sale" else -1
        for part in added or []:
            row = found.setdefault(part["name"], ModifierRow(name=part["name"]))
            count = sign * Decimal(quantity) * part["quantity"]
            row.quantity += count
            row.amount += count * Decimal(part["price"])
    return found


async def may_see(
    session: AsyncSession, user: User, branch_id: uuid.UUID | None
) -> tuple[bool, list[uuid.UUID]]:
    """Whether costs show, and the locations to report on (empty = all of them)."""
    if not await can(session, user, "reports.view"):
        raise AppError(403, "forbidden", "You don't have permission to see reports.")
    show_cost = await can(session, user, "products.edit") or await can(session, user, "inventory.costs")
    # Locations this person may see; one location when asked for.
    mine = list(await branch_ids_of(session, user))
    if branch_id is None:
        return show_cost, mine
    if mine and branch_id not in mine:
        raise AppError(403, "forbidden", "You don't work at this location.")
    return show_cost, [branch_id]


async def sales_report(
    session: AsyncSession,
    user: User,
    start: date | None,
    end: date | None,
    branch_id: uuid.UUID | None,
    now: datetime | None = None,
) -> SalesReport:
    show_cost, branches = await may_see(session, user, branch_id)
    business = await session.get(Business, user.business_id)
    tz_name = business.timezone if business else "UTC"
    tz = zone(tz_name)
    now = now or datetime.now(UTC)
    period = make_period(start, end, now.astimezone(tz).date())

    low = datetime.combine(period.prev_start, datetime.min.time(), tzinfo=tz).astimezone(UTC)
    high = datetime.combine(period.end + timedelta(days=1), datetime.min.time(), tzinfo=tz).astimezone(UTC)
    where = [Sale.business_id == user.business_id, Sale.created_at >= low, Sale.created_at < high]
    if branches:
        where.append(Sale.branch_id.in_(branches))

    sales = (
        await session.execute(
            select(
                Sale.id,
                Sale.kind,
                Sale.created_at,
                Sale.branch_id,
                Sale.user_id,
                Sale.tax,
                Sale.tip,
                Sale.rounding,
                Sale.taxes,
            ).where(*where)
        )
    ).all()

    # Money per sale from its lines, in one query.
    per_sale: dict[uuid.UUID, _Sum] = defaultdict(_Sum)
    restock_cost: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    line_rows = (
        await session.execute(
            select(
                SaleLine.sale_id,
                SaleLine.restock,
                SaleLine.is_revenue,
                func.sum(SaleLine.quantity * SaleLine.unit_price),
                func.sum(SaleLine.discount),
                func.sum(SaleLine.total),
                func.sum(SaleLine.quantity * func.coalesce(SaleLine.cost, 0)),
                func.sum(SaleLine.quantity),
                func.sum(case((SaleLine.cost.is_(None), SaleLine.total), else_=0)),
            )
            .join(Sale, Sale.id == SaleLine.sale_id)
            .where(*where)
            .group_by(SaleLine.sale_id, SaleLine.restock, SaleLine.is_revenue)
        )
    ).all()
    for sale_id, restock, revenue, gross, discount, net, cost, qty, uncosted in line_rows:
        s = per_sale[sale_id]
        if not revenue:
            s.other += Decimal(net or 0)
            continue
        s.gross += Decimal(gross or 0)
        s.discounts += Decimal(discount or 0)
        s.net += Decimal(net or 0)
        s.cost += Decimal(cost or 0)
        s.quantity += Decimal(qty or 0)
        s.without_cost += Decimal(uncosted or 0)
        if restock:
            restock_cost[sale_id] += Decimal(cost or 0)

    current = _Acc()
    previous = _Acc()
    by_point: dict[int, _Acc] = defaultdict(_Acc)
    by_hour: dict[int, _Acc] = defaultdict(_Acc)
    by_weekday: dict[int, _Acc] = defaultdict(_Acc)
    before_point: dict[int, _Acc] = defaultdict(_Acc)
    by_staff: dict[uuid.UUID | None, _Acc] = defaultdict(_Acc)
    by_branch: dict[uuid.UUID, _Acc] = defaultdict(_Acc)
    taxes: dict[str, Decimal] = defaultdict(lambda: ZERO)
    tax_refunded = ZERO
    in_period: list[uuid.UUID] = []
    for sale_id, kind, created, branch, person, tax, tip, rounding, parts in sales:
        moment = created if created.tzinfo else created.replace(tzinfo=UTC)
        day = local_day(moment, tz)
        money = per_sale.get(sale_id, _Sum())
        # A return only takes back cost for what went back on the shelf.
        back = restock_cost.get(sale_id, ZERO)
        sign = 1 if kind == "sale" else -1
        targets: list[_Acc]
        index = period.bucket(day)
        if index is None:
            if period.in_previous(day):
                # The same place in this period, one period later.
                matching = period.bucket(day + timedelta(days=period.days))
                targets = [previous] if matching is None else [previous, before_point[matching]]
            else:
                continue
        else:
            in_period.append(sale_id)
            targets = [
                current,
                by_point[index],
                by_hour[moment.astimezone(tz).hour],
                by_weekday[day.weekday()],
                by_staff[person],
                by_branch[branch],
            ]
            if kind == "sale":
                for part in parts or []:
                    taxes[str(part.get("name") or "Tax")] += Decimal(str(part.get("amount") or 0))
            else:
                tax_refunded += Decimal(tax or 0)
        for acc in targets:
            acc.add(kind, money, restocked_cost=back if kind == "return" else None)
            acc.tax += sign * Decimal(tax or 0)
            acc.tips += sign * Decimal(tip or 0)
            acc.rounding += sign * Decimal(rounding or 0)

    # Items and categories (current period only).
    items: dict[tuple[Any, ...], _Acc] = {}
    categories: dict[str, _Acc] = defaultdict(_Acc)
    labels: dict[str, _Acc] = {}
    added: dict[str, ModifierRow] = {}
    if in_period:
        rows = (
            await session.execute(
                select(
                    Sale.kind,
                    SaleLine.variant_id,
                    SaleLine.product_name,
                    SaleLine.variant_name,
                    SaleLine.sku,
                    SaleLine.restock,
                    Category.name,
                    func.count(func.distinct(SaleLine.sale_id)),
                    func.sum(SaleLine.quantity),
                    func.sum(SaleLine.quantity * SaleLine.unit_price),
                    func.sum(SaleLine.discount),
                    func.sum(SaleLine.total),
                    func.sum(SaleLine.quantity * func.coalesce(SaleLine.cost, 0)),
                )
                .join(Sale, Sale.id == SaleLine.sale_id)
                .outerjoin(Variant, Variant.id == SaleLine.variant_id)
                .outerjoin(Product, Product.id == Variant.product_id)
                .outerjoin(Category, Category.id == Product.category_id)
                .where(
                    *where,
                    SaleLine.is_revenue,
                    Sale.created_at
                    >= datetime.combine(period.start, datetime.min.time(), tzinfo=tz).astimezone(UTC),
                )
                .group_by(
                    Sale.kind,
                    SaleLine.variant_id,
                    SaleLine.product_name,
                    SaleLine.variant_name,
                    SaleLine.sku,
                    SaleLine.restock,
                    Category.name,
                )
            )
        ).all()
        for (
            kind,
            variant_id,
            product,
            variant,
            sku,
            restock,
            category,
            count,
            qty,
            gross,
            disc,
            net,
            cost,
        ) in rows:
            name = f"{product} · {variant}" if variant else product
            key = (variant_id, name) if variant_id else (None, name)
            acc = items.setdefault(key, _Acc(extra={"sku": sku, "category": category or NO_CATEGORY}))
            group = categories[category or NO_CATEGORY]
            for target in (acc, group):
                if kind == "sale":
                    target.sales += int(count or 0)
                    target.quantity += Decimal(qty or 0)
                    target.gross += Decimal(gross or 0)
                    target.discounts += Decimal(disc or 0)
                    target.cost += Decimal(cost or 0)
                else:
                    target.extra["returned"] = target.extra.get("returned", ZERO) + Decimal(qty or 0)
                    target.returns += Decimal(net or 0)
                    if restock:
                        target.cost -= Decimal(cost or 0)

        labels = await _by_label(session, user.business_id, items)
        added = await _modifiers(session, where, in_period)

    # Payments by method.
    payments: dict[str, PaymentRow] = {}
    if in_period:
        pay_rows = (
            await session.execute(
                select(SalePayment.name, Sale.kind, func.count(), func.sum(SalePayment.amount))
                .join(Sale, Sale.id == SalePayment.sale_id)
                .where(Sale.id.in_(in_period))
                .group_by(SalePayment.name, Sale.kind)
            )
        ).all()
        for name, kind, count, amount in pay_rows:
            row = payments.setdefault(name, PaymentRow(name=name))
            value = Decimal(amount or 0)
            if kind == "sale":
                row.count += int(count)
                row.taken += value
            else:
                row.refunded += value
            row.net = row.taken - row.refunded

    names = dict(
        (
            await session.execute(
                select(Branch.id, Branch.name).where(Branch.business_id == user.business_id)
            )
        ).all()
    )
    people = dict(
        (
            await session.execute(
                select(User.id, User.name).where(User.id.in_({p for p in by_staff if p is not None}))
            )
        ).all()
    )
    points = []
    for i, first in enumerate(period.starts):
        acc = by_point.get(i, _Acc())
        points.append(
            Point(
                start=first,
                label=period.label(i),
                net=_money(acc.net),
                before=_money(before_point[i].net),
                sales_count=acc.sales,
            )
        )
    weekdays = Counter((period.start + timedelta(days=i)).weekday() for i in range(period.days))

    def by_net(row: GroupRow | ItemRow) -> tuple[Decimal, str]:
        return (-row.net, row.name)

    item_rows = sorted(
        (
            ItemRow(
                variant_id=key[0],
                name=key[1],
                sku=acc.extra.get("sku"),
                category=acc.extra.get("category", NO_CATEGORY),
                sold=acc.quantity,
                returned=acc.extra.get("returned", ZERO),
                gross=_money(acc.gross),
                discounts=_money(acc.discounts),
                returns=_money(acc.returns),
                net=_money(acc.net),
                cost=_money(acc.cost) if show_cost else None,
                profit=_money(acc.net - acc.cost) if show_cost else None,
            )
            for key, acc in items.items()
        ),
        key=by_net,
    )
    return SalesReport(
        start=period.start,
        end=period.end,
        unit=period.unit,
        timezone=tz_name,
        branch_id=branch_id,
        show_cost=show_cost,
        current=_totals(current, show_cost),
        previous=_totals(previous, show_cost),
        points=points,
        hours=[
            HourRow(hour=h, net=_money(by_hour[h].net), sales_count=by_hour[h].sales)
            for h in range(24)
            if h in by_hour
        ],
        weekdays=[
            WeekdayRow(weekday=d, days=n, net=_money(by_weekday[d].net), sales_count=by_weekday[d].sales)
            for d, n in sorted(weekdays.items())
        ],
        payments=sorted(
            (
                p.model_copy(
                    update={"taken": _money(p.taken), "refunded": _money(p.refunded), "net": _money(p.net)}
                )
                for p in payments.values()
            ),
            key=lambda p: -p.net,
        ),
        taxes=[TaxRow(name=n, amount=_money(a)) for n, a in sorted(taxes.items())],
        tax_refunded=_money(tax_refunded),
        categories=sorted((_group(acc, name, show_cost) for name, acc in categories.items()), key=by_net),
        labels=sorted((_group(acc, name, show_cost) for name, acc in labels.items()), key=by_net),
        modifiers=sorted(
            (m.model_copy(update={"amount": _money(m.amount)}) for m in added.values()),
            key=lambda m: (-m.quantity, m.name),
        ),
        items=item_rows,
        staff=sorted(
            (
                _group(acc, people.get(p, "Former staff") if p else "Unknown", show_cost, p)
                for p, acc in by_staff.items()
            ),
            key=by_net,
        ),
        locations=sorted(
            (_group(acc, names.get(b, "Location"), show_cost, b) for b, acc in by_branch.items()),
            key=by_net,
        ),
    )
