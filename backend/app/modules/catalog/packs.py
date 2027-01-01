"""Packs of a variant (a carton of 10) and its other barcodes.

Stock, prices and sales stay in single units: a pack only says how many of them it holds. A pack of 1
is simply another barcode of the same item, e.g. after the maker changed the box.
"""

import uuid
from collections.abc import Collection

from sqlalchemy import ColumnElement, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import Variant, VariantPack
from app.modules.catalog.schemas import PackIn, PackOut

MOST = 30  # per variant


def _out(row: VariantPack) -> PackOut:
    return PackOut(name=row.name, units=row.units, barcode=row.barcode)


def has_code(business_id: uuid.UUID, code: str) -> ColumnElement[bool]:
    """The variant has this as one of its other barcodes, or on one of its packs."""
    return Variant.id.in_(
        select(VariantPack.variant_id).where(
            VariantPack.business_id == business_id, func.lower(VariantPack.barcode) == code.lower()
        )
    )


async def of_variants(session: AsyncSession, ids: Collection[uuid.UUID]) -> dict[uuid.UUID, list[PackOut]]:
    found: dict[uuid.UUID, list[PackOut]] = {}
    if ids:
        for row in await session.scalars(
            select(VariantPack)
            .where(VariantPack.variant_id.in_(ids))
            .order_by(VariantPack.sort_order, VariantPack.id)
        ):
            found.setdefault(row.variant_id, []).append(_out(row))
    return found


async def of_business(session: AsyncSession, business_id: uuid.UUID) -> dict[uuid.UUID, list[PackOut]]:
    found: dict[uuid.UUID, list[PackOut]] = {}
    for row in await session.scalars(
        select(VariantPack)
        .where(VariantPack.business_id == business_id)
        .order_by(VariantPack.sort_order, VariantPack.id)
    ):
        found.setdefault(row.variant_id, []).append(_out(row))
    return found


async def taken(
    session: AsyncSession,
    business_id: uuid.UUID,
    codes: Collection[str],
    *,
    product_id: uuid.UUID | None = None,
    kept: Collection[uuid.UUID] = (),
) -> str | None:
    """One of the barcodes that a pack already has. Not counted: packs of `product_id`, which are
    being replaced, except those of its variants in `kept`."""
    if not codes:
        return None
    query = (
        select(VariantPack.barcode)
        .join(Variant, Variant.id == VariantPack.variant_id)
        .where(
            VariantPack.business_id == business_id,
            func.lower(VariantPack.barcode).in_([c.lower() for c in codes]),
        )
    )
    if product_id:
        query = query.where(or_(Variant.product_id != product_id, Variant.id.in_(kept)))
    return await session.scalar(query.limit(1))


async def clear(session: AsyncSession, ids: Collection[uuid.UUID]) -> None:
    if ids:
        await session.execute(delete(VariantPack).where(VariantPack.variant_id.in_(ids)))


def add(session: AsyncSession, business_id: uuid.UUID, variant_id: uuid.UUID, packs: list[PackIn]) -> None:
    session.add_all(
        VariantPack(
            business_id=business_id,
            variant_id=variant_id,
            name=pack.name,
            units=pack.units,
            barcode=pack.barcode,
            sort_order=place,
        )
        for place, pack in enumerate(packs)
    )
