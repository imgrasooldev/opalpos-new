"""Barcodes the shop makes itself, for items that came without one."""

import secrets
import uuid
from collections.abc import Collection

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import utcnow
from app.modules.auth.models import User
from app.modules.catalog import packs
from app.modules.catalog.models import Product, Variant


def new_code() -> str:
    """An EAN-13 that starts with 2, the range kept for a shop's own codes."""
    digits = "2" + "".join(str(secrets.randbelow(10)) for _ in range(11))
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(digits))
    return digits + str(-total % 10)


async def give(session: AsyncSession, user: User, ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
    """A new barcode for each of these variants that has none. The others are left as they are."""
    rows = list(
        await session.scalars(
            select(Variant).where(
                Variant.business_id == user.business_id,
                Variant.id.in_(set(ids)),
                func.coalesce(Variant.barcode, "") == "",
            )
        )
    )
    made: dict[uuid.UUID, str] = {}
    for row in rows:
        while True:
            code = new_code()
            used = code in made.values() or await session.scalar(
                select(Variant.id).where(Variant.business_id == user.business_id, Variant.barcode == code)
            )
            if not used and not await packs.taken(session, user.business_id, {code}):
                break
        row.barcode = made[row.id] = code
    for product in await session.scalars(select(Product).where(Product.id.in_({r.product_id for r in rows}))):
        product.updated_at = utcnow()
    await session.commit()
    return made
