"""Which price an item sells at, at a location."""

import uuid
from collections.abc import Iterable
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.business.models import Branch
from app.modules.catalog.models import PriceList, PriceListPrice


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
