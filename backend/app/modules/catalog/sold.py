"""How many of each product sold lately, for the product list and its side panel."""

import uuid
from collections.abc import Collection
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import utcnow
from app.core.periods import day_bounds, local_day, zone
from app.modules.auth.models import User
from app.modules.business.models import Business
from app.modules.catalog.models import Variant
from app.modules.catalog.schemas import ProductSales
from app.modules.sales.models import Sale, SaleLine

DAYS = 30
ZERO = Decimal(0)


def _where(user: User, start: datetime, branch_id: uuid.UUID | None) -> list[Any]:
    where = [Sale.business_id == user.business_id, Sale.kind == "sale", Sale.created_at >= start]
    if branch_id:
        where.append(Sale.branch_id == branch_id)
    return where


async def _start(session: AsyncSession, user: User) -> tuple[datetime, Any]:
    """Midnight at the shop, 30 days ago with today counted."""
    business = await session.get(Business, user.business_id)
    tz = zone(business.timezone if business else None)
    low, _ = day_bounds(local_day(utcnow(), tz) - timedelta(days=DAYS - 1), None, tz)
    assert low is not None
    return low.astimezone(utcnow().tzinfo), tz


async def totals(session: AsyncSession, user: User, branch_id: uuid.UUID | None) -> Any:
    """A subquery (pid, n) to sort the list by."""
    start, _ = await _start(session, user)
    return (
        select(Variant.product_id.label("pid"), func.sum(SaleLine.quantity - SaleLine.returned).label("n"))
        .join(SaleLine, SaleLine.variant_id == Variant.id)
        .join(Sale, Sale.id == SaleLine.sale_id)
        .where(*_where(user, start, branch_id))
        .group_by(Variant.product_id)
        .subquery()
    )


async def recent(
    session: AsyncSession, user: User, ids: Collection[uuid.UUID], branch_id: uuid.UUID | None
) -> list[ProductSales]:
    start, tz = await _start(session, user)
    first = local_day(start, tz)
    found: dict[uuid.UUID, ProductSales] = {}
    for product_id, variant_id, at, quantity in await session.execute(
        select(Variant.product_id, Variant.id, Sale.created_at, SaleLine.quantity - SaleLine.returned)
        .join(SaleLine, SaleLine.variant_id == Variant.id)
        .join(Sale, Sale.id == SaleLine.sale_id)
        .where(*_where(user, start, branch_id), Variant.product_id.in_(set(ids)))
    ):
        n = Decimal(quantity)
        row = found.setdefault(
            product_id, ProductSales(product_id=product_id, sold=ZERO, daily=[ZERO] * DAYS, variants={})
        )
        row.sold += n
        row.variants[variant_id] = row.variants.get(variant_id, ZERO) + n
        # A till with a wrong clock can send a sale from "tomorrow".
        row.daily[min((local_day(at, tz) - first).days, DAYS - 1)] += n
    return list(found.values())
