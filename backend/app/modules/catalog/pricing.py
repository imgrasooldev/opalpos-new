"""Which price an item sells at: at a location, and for a customer."""

import uuid
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import ColumnElement, Select, delete, func, insert, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.business.models import Branch
from app.modules.catalog.models import Category, PriceList, PriceListPrice, Product, Variant
from app.modules.catalog.schemas import PriceListFill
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
        inside = select(Category.id).where(
            or_(Category.id == data.category_id, Category.parent_id == data.category_id)
        )
        query = query.where(Product.category_id.in_(inside))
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
