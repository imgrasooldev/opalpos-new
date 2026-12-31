"""Which price an item sells at: at a location, and for a customer."""

import uuid
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from sqlalchemy import ColumnElement, Select, String, and_, cast, delete, func, insert, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.business.models import Branch
from app.modules.catalog.models import Category, PriceList, PriceListPrice, Product, Variant
from app.modules.catalog.packs import has_code
from app.modules.catalog.schemas import GroupPrice, GroupPricePage, GroupPricesIn, PriceListFill
from app.modules.customers.models import Customer, CustomerGroup, CustomerGroupMember

CENT = Decimal("0.01")
CHUNK = 500


async def location_price_list(
    session: AsyncSession, business_id: uuid.UUID, branch_id: uuid.UUID | None
) -> uuid.UUID | None:
    """The active price list a location of this shop sells at, if it has one."""
    if branch_id is None:
        return None
    return await session.scalar(
        select(PriceList.id)
        .join(Branch, Branch.price_list_id == PriceList.id)
        .where(Branch.id == branch_id, Branch.business_id == business_id, PriceList.is_active)
    )


async def location_prices(
    session: AsyncSession,
    business_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    variant_ids: Iterable[uuid.UUID],
) -> dict[uuid.UUID, Decimal]:
    """Prices from the location's price list; variants not on it sell at their own price."""
    ids = list(variant_ids)
    list_id = await location_price_list(session, business_id, branch_id)
    if list_id is None or not ids:
        return {}
    rows = await session.execute(
        select(PriceListPrice.variant_id, PriceListPrice.price).where(
            PriceListPrice.price_list_id == list_id, PriceListPrice.variant_id.in_(ids)
        )
    )
    return {variant_id: price for variant_id, price in rows}


async def customer_prices(
    session: AsyncSession,
    business_id: uuid.UUID,
    customer: Customer,
    variant_ids: Iterable[uuid.UUID],
) -> dict[uuid.UUID, Decimal]:
    """The customer's own price list; what isn't on it comes from the lists of their groups (the lowest one).
    A list that is off is never used."""
    ids = list(variant_ids)
    if not ids:
        return {}

    def on(lists: ColumnElement[bool]) -> Select[uuid.UUID, Decimal]:
        return (
            select(PriceListPrice.variant_id, func.min(PriceListPrice.price))
            .join(PriceList, PriceList.id == PriceListPrice.price_list_id)
            .where(
                PriceList.business_id == business_id,
                PriceList.is_active,
                PriceListPrice.variant_id.in_(ids),
                lists,
            )
            .group_by(PriceListPrice.variant_id)
        )

    of_groups = (
        select(CustomerGroup.price_list_id)
        .join(CustomerGroupMember, CustomerGroupMember.group_id == CustomerGroup.id)
        .where(CustomerGroupMember.customer_id == customer.id, CustomerGroup.price_list_id.is_not(None))
    )
    prices = dict((await session.execute(on(PriceList.id.in_(of_groups)))).all())
    if customer.price_list_id:
        prices |= dict((await session.execute(on(PriceList.id == customer.price_list_id))).all())
    return prices


def _inside(category_id: uuid.UUID) -> Select[uuid.UUID]:
    """The category and the ones under it."""
    return select(Category.id).where(or_(Category.id == category_id, Category.parent_id == category_id))


async def fill_list(
    session: AsyncSession, business_id: uuid.UUID, list_id: uuid.UUID, data: PriceListFill
) -> int:
    """Prices on a list from the normal ones, e.g. 15% lower. Items without a price of their own are left out."""
    query = (
        select(Variant.id, Variant.price)
        .join(Product, Product.id == Variant.product_id)
        .where(
            Variant.business_id == business_id,
            Variant.is_active,
            Variant.price > 0,
            Product.is_active,
            Product.variable_price.is_(False),
        )
    )
    if data.category_id:
        query = query.where(Product.category_id.in_(_inside(data.category_id)))
    if data.only_missing:
        there = select(PriceListPrice.variant_id).where(PriceListPrice.price_list_id == list_id)
        query = query.where(Variant.id.not_in(there))
    rows = (await session.execute(query)).all()
    for start in range(0, len(rows), CHUNK):
        part = rows[start : start + CHUNK]
        await session.execute(
            delete(PriceListPrice).where(
                PriceListPrice.price_list_id == list_id, PriceListPrice.variant_id.in_([v for v, _ in part])
            )
        )
        await session.execute(
            insert(PriceListPrice),
            [
                {
                    "price_list_id": list_id,
                    "variant_id": variant_id,
                    # Never free: a 90% cut of 4 cents is still a cent.
                    "price": max(
                        (Decimal(price) * (100 + data.percent) / 100).quantize(CENT, ROUND_HALF_UP), CENT
                    ),
                }
                for variant_id, price in part
            ],
        )
    await session.commit()
    return len(rows)


async def prices_on(
    session: AsyncSession,
    business_id: uuid.UUID,
    list_id: uuid.UUID,
    *,
    search: str | None,
    category_id: uuid.UUID | None,
    show: Literal["all", "set", "missing"],
    page: int,
    page_size: int,
) -> GroupPricePage:
    """Everything on sale with its normal price and its price on this list, to type them in one table."""
    query = (
        select(Variant, Product, PriceListPrice.price)
        .join(Product, Product.id == Variant.product_id)
        .outerjoin(
            PriceListPrice,
            (PriceListPrice.variant_id == Variant.id) & (PriceListPrice.price_list_id == list_id),
        )
        .where(
            Variant.business_id == business_id,
            Variant.is_active,
            Product.is_active,
            # Their price is typed at the register.
            Product.variable_price.is_(False),
        )
    )
    if search and (text := search.strip().lower()):
        values = func.lower(cast(Variant.option_values, String))
        words = [
            or_(
                func.lower(Product.name).contains(word, autoescape=True),
                values.contains(word, autoescape=True),
            )
            for word in text.split()[:5]
        ]
        query = query.where(
            or_(
                func.lower(Variant.barcode) == text,
                func.lower(Variant.sku) == text,
                has_code(business_id, text),
                and_(*words),
            )
        )
    if category_id:
        query = query.where(Product.category_id.in_(_inside(category_id)))
    if show != "all":
        there = PriceListPrice.price.is_not(None)
        query = query.where(there if show == "set" else ~there)
    total = await session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    rows = await session.execute(
        query.order_by(func.lower(Product.name), Product.id, Variant.sort_order, Variant.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return GroupPricePage(
        items=[
            GroupPrice(
                variant_id=variant.id,
                product_id=product.id,
                product_name=product.name,
                variant_name=" / ".join(variant.option_values or []),
                sku=variant.sku,
                normal=variant.price,
                price=price,
            )
            for variant, product, price in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


async def set_prices(
    session: AsyncSession, business_id: uuid.UUID, list_id: uuid.UUID, data: GroupPricesIn
) -> int:
    """Types prices on a list; null takes the item off it. Returns how many were sent."""
    wanted = {p.variant_id: p.price for p in data.prices}
    known = set(
        await session.scalars(
            select(Variant.id).where(Variant.business_id == business_id, Variant.id.in_(wanted))
        )
    )
    if len(known) != len(wanted):
        raise AppError(404, "not_found", "An item was not found. Load the page again.")
    await session.execute(
        delete(PriceListPrice).where(
            PriceListPrice.price_list_id == list_id, PriceListPrice.variant_id.in_(wanted)
        )
    )
    rows = [
        {"price_list_id": list_id, "variant_id": variant_id, "price": price}
        for variant_id, price in wanted.items()
        if price is not None
    ]
    if rows:
        await session.execute(insert(PriceListPrice), rows)
    await session.commit()
    return len(wanted)
