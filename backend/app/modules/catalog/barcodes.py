"""Barcodes the shop makes itself, for items that came without one."""

import secrets
import uuid
from collections.abc import Collection
from dataclasses import dataclass

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import utcnow
from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.catalog import packs
from app.modules.catalog.models import Product, Variant, VariantPack
from app.modules.team.permissions import can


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


@dataclass
class Scanned:
    variant_id: uuid.UUID
    units: int = 1
    name: str | None = None


def _long(short: str) -> str:
    """The 12 digits behind the small 8-digit barcode of a cigarette pack or a lighter (UPC-E)."""
    d, last = short[1:7], short[6]
    if last in "012":
        body = f"{d[:2]}{last}0000{d[2:5]}"
    elif last == "3":
        body = f"{d[:3]}00000{d[3:5]}"
    elif last == "4":
        body = f"{d[:4]}00000{d[4]}"
    else:
        body = f"{d[:5]}0000{last}"
    return f"{short[0]}{body}{short[7]}"


def _shorts(long: str) -> list[str]:
    b, check = long[1:11], long[11]
    tries = (b[:2] + b[7:10] + b[2], b[:3] + b[8:10] + "3", b[:4] + b[9] + "4", b[:5] + b[9])
    return [s for s in (f"{long[0]}{t}{check}" for t in tries) if _long(s) == long]


def _valid(code: str) -> bool:
    return sum(int(d) * (1 if i % 2 else 3) for i, d in enumerate(reversed(code[:-1]))) % 10 == (
        -int(code[-1]) % 10
    )


def same(code: str) -> list[str]:
    """Every way one US barcode is written: 12 digits, 13 with a 0 in front, or the small one of 8.
    Scanners and phones don't agree on which they send."""
    code = code.strip().lower()
    if not (code.isascii() and code.isdigit()):
        return [code]
    full = code[1:] if len(code) == 13 and code[0] == "0" else code
    if len(code) == 8 and code[0] in "01" and _valid(_long(code)):
        full = _long(code)
    if len(full) != 12:
        return [code]
    return list(dict.fromkeys([code, full, f"0{full}", *(_shorts(full) if full[0] in "01" else [])]))


async def find(session: AsyncSession, business_id: uuid.UUID, code: str) -> Scanned | None:
    """The item with this barcode, one of its cartons, or else with this SKU. Active items come first."""
    codes = same(code)
    on_sale = case((Variant.is_active & Product.is_active, 0), else_=1)
    items = select(Variant.id).join(Product, Product.id == Variant.product_id)
    mine = items.where(Variant.business_id == business_id).order_by(on_sale, Variant.id).limit(1)
    if found := await session.scalar(mine.where(func.lower(Variant.barcode).in_(codes))):
        return Scanned(found)
    pack = await session.scalar(
        select(VariantPack)
        .join(Variant, Variant.id == VariantPack.variant_id)
        .join(Product, Product.id == Variant.product_id)
        .where(VariantPack.business_id == business_id, func.lower(VariantPack.barcode).in_(codes))
        .order_by(on_sale, VariantPack.id)
        .limit(1)
    )
    if pack:
        return Scanned(pack.variant_id, pack.units, pack.name)
    if found := await session.scalar(mine.where(func.lower(Variant.sku).in_(codes))):
        return Scanned(found)
    return None


async def learn(session: AsyncSession, user: User, variant_id: uuid.UUID, code: str) -> None:
    """Saves a barcode nobody has on this item: its own if it has none, else one more. Not committed."""
    if not await can(session, user, "products.edit"):
        raise AppError(403, "forbidden", "You don't have permission to save a barcode on an item.")
    variant = await session.get(Variant, variant_id)
    if variant is None or variant.business_id != user.business_id:
        raise AppError(404, "not_found", "Item not found.")
    if not variant.barcode:
        variant.barcode = code
    else:
        have = len((await packs.of_variants(session, [variant.id])).get(variant.id, []))
        if have >= packs.MOST:
            raise AppError(422, "too_many_barcodes", f"An item can have up to {packs.MOST} more barcodes.")
        session.add(
            VariantPack(
                business_id=user.business_id, variant_id=variant.id, units=1, barcode=code, sort_order=have
            )
        )
    product = await session.get(Product, variant.product_id)
    if product:
        product.updated_at = utcnow()
    await session.flush()
