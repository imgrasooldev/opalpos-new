"""Slow stock: on the shelf, but nobody bought it for a while, and the money stuck in it."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import utcnow
from app.modules.auth.models import User
from app.modules.catalog.models import Category, Product, Unit, Variant
from app.modules.inventory import items as docs
from app.modules.inventory.models import StockLevel, StockMovement
from app.modules.inventory.schemas import SlowPage, SlowRow
from app.modules.inventory.service import matching, variant_name
from app.modules.sales.models import Sale, SaleLine

SlowSort = Literal["value", "idle"]


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


async def slow_stock(
    session: AsyncSession,
    user: User,
    *,
    days: int,
    branch_id: uuid.UUID | None,
    search: str | None,
    category_id: uuid.UUID | None,
    sort: SlowSort,
    show_cost: bool,
    page: int,
    page_size: int,
) -> SlowPage:
    if branch_id:
        await docs.branch_of(session, user, branch_id, open_only=False)
    now = utcnow()
    limit = now - timedelta(days=days)

    levels = select(StockLevel.variant_id, func.sum(StockLevel.quantity).label("qty")).where(
        StockLevel.business_id == user.business_id
    )
    sales = (
        select(SaleLine.variant_id, func.max(Sale.created_at).label("at"))
        .join(Sale, Sale.id == SaleLine.sale_id)
        .where(
            Sale.business_id == user.business_id,
            Sale.kind == "sale",
            SaleLine.quantity > SaleLine.returned,
            SaleLine.variant_id.is_not(None),
        )
    )
    # Each time a location went from none to some. What a customer or a supplier gave back is not new.
    arrivals = select(
        StockMovement.variant_id, StockMovement.branch_id, func.max(StockMovement.created_at).label("at")
    ).where(
        StockMovement.business_id == user.business_id,
        StockMovement.quantity_after > 0,
        StockMovement.quantity_after - StockMovement.change <= 0,
        StockMovement.reason.not_in(("sale_return", "supplier_return")),
    )
    if branch_id:
        levels = levels.where(StockLevel.branch_id == branch_id)
        sales = sales.where(Sale.branch_id == branch_id)
        arrivals = arrivals.where(StockMovement.branch_id == branch_id)
    else:
        # Moved between the shop's own locations: not new to the shop.
        arrivals = arrivals.where(StockMovement.reason != "transfer_in")
    level = levels.group_by(StockLevel.variant_id).subquery()
    sold = sales.group_by(SaleLine.variant_id).subquery()
    came = arrivals.group_by(StockMovement.variant_id, StockMovement.branch_id).subquery()
    # The location that has had it longest, of those that still have some.
    arrived = (
        select(came.c.variant_id, func.min(came.c.at).label("at"))
        .join(
            StockLevel,
            (StockLevel.variant_id == came.c.variant_id) & (StockLevel.branch_id == came.c.branch_id),
        )
        .where(StockLevel.quantity > 0)
        .group_by(came.c.variant_id)
        .subquery()
    )

    since = func.coalesce(arrived.c.at, Variant.created_at)
    found = (
        select(
            Variant.id.label("id"),
            Variant.product_id.label("product_id"),
            Variant.option_values.label("option_values"),
            Variant.sku.label("sku"),
            Variant.barcode.label("barcode"),
            Variant.price.label("price"),
            Variant.cost.label("cost"),
            Product.name.label("product_name"),
            Category.name.label("category"),
            Unit.abbreviation.label("unit"),
            level.c.qty.label("qty"),
            sold.c.at.label("sold_at"),
            since.label("since"),
            case((sold.c.at > since, sold.c.at), else_=since).label("idle_from"),
        )
        .join(Product, Product.id == Variant.product_id)
        .join(level, level.c.variant_id == Variant.id)
        .outerjoin(sold, sold.c.variant_id == Variant.id)
        .outerjoin(arrived, arrived.c.variant_id == Variant.id)
        .outerjoin(Category, Category.id == Product.category_id)
        .outerjoin(Unit, Unit.id == Product.unit_id)
        .where(
            Variant.business_id == user.business_id,
            Variant.is_active,
            Product.is_active,
            Product.track_stock,
            level.c.qty > 0,
            or_(sold.c.at.is_(None), sold.c.at < limit),
            since < limit,
            *matching(user.business_id, search, category_id),
        )
        .subquery()
    )

    total, units, at_cost, at_price, no_cost = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(found.c.qty), 0),
                func.coalesce(func.sum(found.c.qty * found.c.cost), 0),
                func.coalesce(func.sum(found.c.qty * found.c.price), 0),
                func.coalesce(func.sum(case((found.c.cost.is_(None), 1), else_=0)), 0),
            ).select_from(found)
        )
    ).one()
    money = found.c.qty * (func.coalesce(found.c.cost, 0) if show_cost else found.c.price)
    first = money.desc() if sort == "value" else found.c.idle_from
    rows = await session.execute(
        select(found)
        .order_by(first, found.c.idle_from, found.c.product_name, found.c.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = []
    for row in rows.mappings():
        on_hand = Decimal(row["qty"])
        cost = row["cost"] if show_cost else None
        items.append(
            SlowRow(
                variant_id=row["id"],
                product_id=row["product_id"],
                product_name=row["product_name"],
                variant_name=variant_name(list(row["option_values"] or [])),
                sku=row["sku"],
                barcode=row["barcode"],
                category=row["category"],
                unit=row["unit"],
                on_hand=docs.q3(on_hand),
                price=row["price"],
                cost=cost,
                value_at_cost=docs.q2(on_hand * cost) if cost is not None else None,
                value_at_price=docs.q2(on_hand * row["price"]),
                last_sold_at=row["sold_at"],
                in_stock_since=row["since"],
                idle_days=(now - _utc(row["idle_from"])).days,
            )
        )
    return SlowPage(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        days=days,
        units=docs.q3(Decimal(units)),
        value_at_cost=docs.q2(Decimal(at_cost)) if show_cost else None,
        value_at_price=docs.q2(Decimal(at_price)),
        without_cost=int(no_cost) if show_cost else None,
    )
