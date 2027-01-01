"""Stock on hand: change it (with a reason and who did it), list it, and its history.

Every change goes through change_stock so the level and its history row always agree.
"""

import uuid
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from sqlalchemy import ColumnElement, and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.business.models import Branch
from app.modules.catalog.models import Category, Product, Unit, Variant
from app.modules.catalog.packs import has_code
from app.modules.inventory.lots import LotPart, add_lot, take_lots, trim_to
from app.modules.inventory.models import StockLevel, StockMovement
from app.modules.inventory.schemas import (
    AdjustIn,
    AdjustResult,
    HistoryPage,
    HistoryRow,
    ReorderIn,
    StockPage,
    StockRow,
    StockSummary,
)

CENT = Decimal("0.01")
ADDS = {"initial", "received", "returned"}
LOSSES = ("damaged", "theft", "lost", "expired")
COUNTS = ("count", "recount")


def variant_name(option_values: list[str]) -> str:
    return " / ".join(option_values)


async def change_stock(
    session: AsyncSession,
    *,
    business_id: uuid.UUID,
    variant_id: uuid.UUID,
    branch_id: uuid.UUID,
    reason: str,
    user_id: uuid.UUID | None,
    change: Decimal | None = None,
    set_to: Decimal | None = None,
    note: str | None = None,
    lots_in: list[LotPart] | None = None,
    taken: list[LotPart] | None = None,
    use_lots: bool = True,
) -> StockMovement:
    """Add `change` (may be negative) or set the count to `set_to`. Stock may go below zero (sold before received).

    Expiry batches follow along: stock that leaves comes off the batch that expires first (what was taken
    is added to `taken`); stock that comes in with `lots_in` starts or tops up those batches.
    """
    level = await session.get(StockLevel, (variant_id, branch_id))
    if level is None:
        level = StockLevel(
            variant_id=variant_id, branch_id=branch_id, business_id=business_id, quantity=Decimal(0)
        )
        session.add(level)
    before = Decimal(level.quantity or 0)
    after = set_to if set_to is not None else before + (change or Decimal(0))
    level.quantity = after
    delta = after - before
    if use_lots and delta < 0:
        parts = await take_lots(session, branch_id=branch_id, variant_id=variant_id, quantity=-delta)
        if taken is not None:
            taken.extend(parts)
    elif use_lots and delta > 0 and lots_in:
        left = delta
        for part in lots_in:
            amount = min(part.quantity, left)
            if amount <= 0:
                break
            await add_lot(
                session,
                business_id=business_id,
                branch_id=branch_id,
                variant_id=variant_id,
                part=LotPart(part.expires_on, part.lot_code, amount),
            )
            left -= amount
        if before < 0:
            await trim_to(session, branch_id=branch_id, variant_id=variant_id, on_hand=after)
    unit_cost = None
    if delta and reason in (*LOSSES, *COUNTS):
        variant = await session.get(Variant, variant_id)
        unit_cost = variant.cost if variant else None
    movement = StockMovement(
        business_id=business_id,
        variant_id=variant_id,
        branch_id=branch_id,
        change=after - before,
        quantity_after=after,
        reason=reason,
        unit_cost=unit_cost,
        note=note,
        user_id=user_id,
    )
    session.add(movement)
    return movement


async def new_cost(
    session: AsyncSession, variant_id: uuid.UUID, quantity: Decimal, unit_cost: Decimal
) -> None:
    """Before stock comes in: the purchase price becomes the average of what is there and what comes."""
    variant = await session.get(Variant, variant_id)
    if variant is None:
        return
    before = Decimal(
        await session.scalar(
            select(func.coalesce(func.sum(StockLevel.quantity), 0)).where(
                StockLevel.variant_id == variant_id, StockLevel.quantity > 0
            )
        )
        or 0
    )
    if variant.cost is None or before <= 0:
        variant.cost = unit_cost.quantize(CENT, ROUND_HALF_UP)
    else:
        average = (before * variant.cost + quantity * unit_cost) / (before + quantity)
        variant.cost = average.quantize(CENT, ROUND_HALF_UP)


async def _branch(session: AsyncSession, user: User, branch_id: uuid.UUID) -> Branch:
    branch = await session.get(Branch, branch_id)
    if branch is None or branch.business_id != user.business_id:
        raise AppError(404, "not_found", "Location not found.")
    return branch


async def adjust(session: AsyncSession, user: User, data: AdjustIn) -> AdjustResult:
    branch = await _branch(session, user, data.branch_id)
    if not branch.is_active:
        raise AppError(409, "location_closed", "This location is closed.")
    ids = {line.variant_id for line in data.lines}
    if len(ids) != len(data.lines):
        raise AppError(422, "duplicate_item", "An item is listed twice.")
    rows = (
        await session.execute(
            select(Variant.id, Product.track_stock, Product.name, Unit.allow_decimal)
            .join(Product, Product.id == Variant.product_id)
            .outerjoin(Unit, Unit.id == Product.unit_id)
            .where(Variant.business_id == user.business_id, Variant.id.in_(ids))
        )
    ).all()
    found = {row[0]: row for row in rows}
    if set(found) != ids:
        raise AppError(404, "not_found", "Item not found.")
    for line in data.lines:
        _, tracked, name, decimals = found[line.variant_id]
        if not tracked:
            raise AppError(409, "not_tracked", f"{name} doesn't track stock. Turn on stock tracking first.")
        if not decimals and line.quantity != line.quantity.to_integral_value():
            raise AppError(422, "whole_numbers", f"{name} is counted in whole numbers.")
        if data.reason != "recount" and line.quantity <= 0:
            raise AppError(422, "quantity_required", f"Enter how many for {name}.")
        if line.unit_cost is not None and data.reason not in ("initial", "received"):
            raise AppError(422, "no_cost", "Only stock that comes in has a cost.")
    for line in data.lines:
        if data.reason == "recount":
            await change_stock(
                session,
                business_id=user.business_id,
                variant_id=line.variant_id,
                branch_id=branch.id,
                reason="recount",
                set_to=line.quantity,
                note=line.note or data.note,
                user_id=user.id,
            )
        else:
            sign = Decimal(1) if data.reason in ADDS else Decimal(-1)
            if line.unit_cost is not None:
                await new_cost(session, line.variant_id, line.quantity, line.unit_cost)
            lots_in = (
                [LotPart(line.expires_on, line.lot_code, line.quantity)]
                if line.expires_on and data.reason == "received"
                else None
            )
            await change_stock(
                session,
                business_id=user.business_id,
                variant_id=line.variant_id,
                branch_id=branch.id,
                reason=data.reason,
                change=sign * line.quantity,
                note=line.note or data.note,
                user_id=user.id,
                lots_in=lots_in,
            )
    await session.commit()
    return AdjustResult(changed=len(data.lines))


def _quantity_column(branch_id: uuid.UUID | None):  # type: ignore[no-untyped-def]
    """Sub-query: variant id -> on hand at the branch (or everywhere)."""
    conditions = [StockLevel.variant_id == Variant.id]
    if branch_id:
        conditions.append(StockLevel.branch_id == branch_id)
    return (
        select(func.coalesce(func.sum(StockLevel.quantity), 0))
        .where(and_(*conditions))
        .correlate(Variant)
        .scalar_subquery()
    )


def _level_column(branch_id: uuid.UUID, column):  # type: ignore[no-untyped-def]
    """Sub-query: one of this location's own stock-level columns for the variant."""
    return (
        select(column)
        .where(StockLevel.variant_id == Variant.id, StockLevel.branch_id == branch_id)
        .correlate(Variant)
        .scalar_subquery()
    )


def _reorder_column(branch_id: uuid.UUID | None):  # type: ignore[no-untyped-def]
    """The reorder point that applies: the location's own, else the item's."""
    if branch_id is None:
        return Variant.reorder_point
    return func.coalesce(_level_column(branch_id, StockLevel.reorder_point), Variant.reorder_point)


def _low_column(branch_id: uuid.UUID | None, qty, point):  # type: ignore[no-untyped-def]
    """Low here: at or below the reorder point. For all locations: low in total, or low at any one location
    (each location with its own reorder point, else the item's)."""
    total_low = and_(point.is_not(None), qty <= point)
    if branch_id is not None:
        return total_low
    somewhere = (
        select(StockLevel.variant_id)
        .where(
            StockLevel.variant_id == Variant.id,
            func.coalesce(StockLevel.reorder_point, Variant.reorder_point).is_not(None),
            StockLevel.quantity <= func.coalesce(StockLevel.reorder_point, Variant.reorder_point),
        )
        .correlate(Variant)
        .exists()
    )
    return or_(total_low, somewhere)


def matching(
    business_id: uuid.UUID, search: str | None, category_id: uuid.UUID | None
) -> list[ColumnElement[bool]]:
    """Items with this name, SKU or barcode, in this category or one under it."""
    found: list[ColumnElement[bool]] = []
    if search and search.strip():
        text = search.strip()
        found.append(
            or_(
                func.lower(Product.name).like(f"%{text.lower()}%"),
                func.lower(Variant.sku) == text.lower(),
                Variant.barcode == text,
                has_code(business_id, text),
            )
        )
    if category_id:
        children = select(Category.id).where(Category.parent_id == category_id)
        found.append(or_(Product.category_id == category_id, Product.category_id.in_(children)))
    return found


StockFilter = Literal["all", "low", "out", "in"]


async def stock(
    session: AsyncSession,
    user: User,
    *,
    branch_id: uuid.UUID | None,
    search: str | None,
    category_id: uuid.UUID | None,
    status: StockFilter,
    show_cost: bool,
    page: int,
    page_size: int,
) -> StockPage:
    if branch_id:
        await _branch(session, user, branch_id)
    qty_col = _quantity_column(branch_id)
    qty = qty_col.label("qty")
    point = _reorder_column(branch_id)
    base = (
        select(
            Variant.id.label("id"),
            Variant.product_id.label("product_id"),
            Variant.option_values.label("option_values"),
            Variant.sku.label("sku"),
            Variant.barcode.label("barcode"),
            Variant.price.label("price"),
            Variant.cost.label("cost"),
            point.label("reorder_point"),
            case((_low_column(branch_id, qty_col, point), True), else_=False).label("low"),
            Variant.sort_order.label("sort_order"),
            Product.name.label("product_name"),
            Category.name.label("category"),
            Unit.abbreviation.label("unit"),
            qty,
        )
        .join(Product, Product.id == Variant.product_id)
        .outerjoin(Category, Category.id == Product.category_id)
        .outerjoin(Unit, Unit.id == Product.unit_id)
        .where(
            Variant.business_id == user.business_id,
            Variant.is_active,
            Product.is_active,
            Product.track_stock,
        )
    )
    sub = base.where(*matching(user.business_id, search, category_id)).subquery()
    filtered = select(sub)
    if status == "low":
        filtered = filtered.where(sub.c.low.is_(True))
    elif status == "out":
        filtered = filtered.where(sub.c.qty <= 0)
    elif status == "in":
        filtered = filtered.where(sub.c.qty > 0)
    total = await session.scalar(select(func.count()).select_from(filtered.subquery())) or 0
    rows = (
        (
            await session.execute(
                filtered.order_by(sub.c.product_name, sub.c.product_id, sub.c.sort_order)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .mappings()
        .all()
    )
    ids = [row["id"] for row in rows]
    by_location: dict[uuid.UUID, dict[uuid.UUID, Decimal]] = {}
    own: dict[uuid.UUID, tuple[Decimal | None, Decimal | None, str | None]] = {}
    if ids:
        levels = await session.execute(
            select(
                StockLevel.variant_id,
                StockLevel.branch_id,
                StockLevel.quantity,
                StockLevel.reorder_point,
                StockLevel.restock_to,
                StockLevel.bin_location,
            ).where(StockLevel.variant_id.in_(ids))
        )
        for variant_id, branch, quantity, point, restock, spot in levels:
            by_location.setdefault(variant_id, {})[branch] = quantity
            if branch == branch_id:
                own[variant_id] = (point, restock, spot)
    from app.modules.purchasing.service import incoming

    coming = await incoming(session, user.business_id, branch_id, set(ids)) if ids else {}
    items = []
    for row in rows:
        on_hand = Decimal(row["qty"] or 0)
        cost = row["cost"] if show_cost else None
        items.append(
            StockRow(
                variant_id=row["id"],
                product_id=row["product_id"],
                product_name=row["product_name"],
                variant_name=variant_name(row["option_values"] or []),
                sku=row["sku"],
                barcode=row["barcode"],
                category=row["category"],
                unit=row["unit"],
                on_hand=on_hand,
                reorder_point=row["reorder_point"],
                location_reorder_point=own.get(row["id"], (None, None, None))[0],
                restock_to=own.get(row["id"], (None, None, None))[1],
                bin_location=own.get(row["id"], (None, None, None))[2],
                incoming=coming.get(row["id"], Decimal(0)),
                low=bool(row["low"]),
                price=row["price"],
                cost=cost,
                value=(cost * on_hand) if cost is not None and on_hand > 0 else None,
                by_location=by_location.get(row["id"], {}),
            )
        )
    return StockPage(items=items, total=total, page=page, page_size=page_size)


async def summary(
    session: AsyncSession, user: User, *, branch_id: uuid.UUID | None, show_cost: bool
) -> StockSummary:
    if branch_id:
        await _branch(session, user, branch_id)
    qty_col = _quantity_column(branch_id)
    point = _reorder_column(branch_id)
    inner = (
        select(
            Variant.price,
            Variant.cost,
            case((_low_column(branch_id, qty_col, point), 1), else_=0).label("low"),
            qty_col.label("qty"),
        )
        .join(Product, Product.id == Variant.product_id)
        .where(
            Variant.business_id == user.business_id, Variant.is_active, Product.is_active, Product.track_stock
        )
        .subquery()
    )
    positive = case((inner.c.qty > 0, inner.c.qty), else_=0)
    row = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(case((inner.c.qty <= 0, 1), else_=0)), 0),
                func.coalesce(func.sum(inner.c.low), 0),
                func.coalesce(func.sum(positive), 0),
                func.coalesce(func.sum(positive * func.coalesce(inner.c.cost, 0)), 0),
                func.coalesce(func.sum(positive * inner.c.price), 0),
            ).select_from(inner)
        )
    ).one()
    return StockSummary(
        tracked=row[0],
        out_of_stock=int(row[1]),
        low_stock=int(row[2]),
        units=Decimal(row[3]),
        value_at_cost=Decimal(row[4]).quantize(Decimal("0.01")) if show_cost else None,
        value_at_price=Decimal(row[5]).quantize(Decimal("0.01")),
    )


async def history(
    session: AsyncSession,
    user: User,
    *,
    branch_id: uuid.UUID | None,
    variant_id: uuid.UUID | None,
    product_id: uuid.UUID | None,
    reason: str | None,
    page: int,
    page_size: int,
) -> HistoryPage:
    query = (
        select(StockMovement, Variant.option_values, Variant.sku, Product.name, Branch.name, User.name)
        .join(Variant, Variant.id == StockMovement.variant_id)
        .join(Product, Product.id == Variant.product_id)
        .join(Branch, Branch.id == StockMovement.branch_id)
        .outerjoin(User, User.id == StockMovement.user_id)
        .where(StockMovement.business_id == user.business_id)
    )
    if branch_id:
        query = query.where(StockMovement.branch_id == branch_id)
    if variant_id:
        query = query.where(StockMovement.variant_id == variant_id)
    if product_id:
        query = query.where(Variant.product_id == product_id)
    if reason:
        query = query.where(StockMovement.reason == reason)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.execute(
        query.order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return HistoryPage(
        items=[
            HistoryRow(
                id=movement.id,
                created_at=movement.created_at,
                variant_id=movement.variant_id,
                product_name=product,
                variant_name=variant_name(values or []),
                sku=sku,
                location=branch,
                reason=movement.reason,
                change=movement.change,
                quantity_after=movement.quantity_after,
                note=movement.note,
                user=who,
            )
            for movement, values, sku, product, branch, who in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


async def set_reorder(session: AsyncSession, user: User, data: ReorderIn) -> AdjustResult:
    """This location's own reorder point, order-up-to level and shelf spot (empty = the item's reorder point)."""
    branch = await _branch(session, user, data.branch_id)
    ids = {line.variant_id for line in data.lines}
    if len(ids) != len(data.lines):
        raise AppError(422, "duplicate_item", "An item is listed twice.")
    found = set(
        await session.scalars(
            select(Variant.id).where(Variant.business_id == user.business_id, Variant.id.in_(ids))
        )
    )
    if found != ids:
        raise AppError(404, "not_found", "Item not found.")
    for line in data.lines:
        if (
            line.reorder_point is not None
            and line.restock_to is not None
            and line.restock_to < line.reorder_point
        ):
            raise AppError(422, "restock_below_reorder", "Order up to must be at least the reorder point.")
        level = await session.get(StockLevel, (line.variant_id, branch.id))
        if level is None:
            level = StockLevel(
                variant_id=line.variant_id,
                branch_id=branch.id,
                business_id=user.business_id,
                quantity=Decimal(0),
            )
            session.add(level)
        level.reorder_point = line.reorder_point
        level.restock_to = line.restock_to
        level.bin_location = line.bin_location or None
    await session.commit()
    return AdjustResult(changed=len(data.lines))
