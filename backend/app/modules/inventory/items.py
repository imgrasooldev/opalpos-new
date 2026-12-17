"""Shared bits for stock documents (transfers, counts, purchase orders): item details and numbering."""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.business.models import Branch
from app.modules.catalog.models import Product, Unit, Variant
from app.modules.inventory.models import StockLevel

THOUSANDTH = Decimal("0.001")
CENT = Decimal("0.01")


def q3(value: Decimal) -> Decimal:
    """Quantities as the database keeps them (3 places), so answers look the same before and after a reload."""
    return value.quantize(THOUSANDTH)


def q2(value: Decimal) -> Decimal:
    return value.quantize(CENT)


@dataclass
class Item:
    variant_id: uuid.UUID
    product_name: str
    variant_name: str
    sku: str | None
    barcode: str | None
    unit: str | None
    tracked: bool
    decimals: bool
    cost: Decimal | None
    active: bool

    def line(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "product_name": self.product_name,
            "variant_name": self.variant_name,
            "sku": self.sku,
            "barcode": self.barcode,
            "unit": self.unit,
        }


async def items(session: AsyncSession, business_id: uuid.UUID, ids: set[uuid.UUID]) -> dict[uuid.UUID, Item]:
    if not ids:
        return {}
    rows = await session.execute(
        select(
            Variant.id,
            Product.name,
            Variant.option_values,
            Variant.sku,
            Variant.barcode,
            Unit.abbreviation,
            Product.track_stock,
            Unit.allow_decimal,
            Variant.cost,
            Variant.is_active & Product.is_active,
        )
        .join(Product, Product.id == Variant.product_id)
        .outerjoin(Unit, Unit.id == Product.unit_id)
        .where(Variant.business_id == business_id, Variant.id.in_(ids))
    )
    return {
        r[0]: Item(
            r[0], r[1], " / ".join(r[2] or []), r[3], r[4], r[5], bool(r[6]), bool(r[7]), r[8], bool(r[9])
        )
        for r in rows
    }


async def stock_items(
    session: AsyncSession,
    business_id: uuid.UUID,
    lines: list[tuple[uuid.UUID, Decimal]],
    *,
    zero_ok: bool = False,
) -> dict[uuid.UUID, Item]:
    """Check lines of (variant, quantity): items exist, track stock, whole numbers where needed, no repeats."""
    ids = {variant_id for variant_id, _ in lines}
    if len(ids) != len(lines):
        raise AppError(422, "duplicate_item", "An item is listed twice.")
    found = await items(session, business_id, ids)
    if set(found) != ids:
        raise AppError(404, "not_found", "Item not found.")
    for variant_id, quantity in lines:
        item = found[variant_id]
        if not item.tracked:
            raise AppError(
                409, "not_tracked", f"{item.product_name} doesn't track stock. Turn on stock tracking first."
            )
        if not item.decimals and quantity != quantity.to_integral_value():
            raise AppError(422, "whole_numbers", f"{item.product_name} is counted in whole numbers.")
        if not zero_ok and quantity <= 0:
            raise AppError(422, "quantity_required", f"Enter how many for {item.product_name}.")
    return found


async def on_hand(
    session: AsyncSession, branch_id: uuid.UUID, ids: set[uuid.UUID]
) -> dict[uuid.UUID, Decimal]:
    if not ids:
        return {}
    rows = await session.execute(
        select(StockLevel.variant_id, StockLevel.quantity).where(
            StockLevel.branch_id == branch_id, StockLevel.variant_id.in_(ids)
        )
    )
    return {variant_id: Decimal(quantity or 0) for variant_id, quantity in rows}


async def next_number(session: AsyncSession, model: Any, business_id: uuid.UUID) -> int:
    """Shop-wide running number for a document type, starting at 1001."""
    current = await session.scalar(select(func.max(model.number)).where(model.business_id == business_id))
    return int(current or 1000) + 1


async def branch_of(
    session: AsyncSession, user: User, branch_id: uuid.UUID, *, open_only: bool = True
) -> Branch:
    branch = await session.get(Branch, branch_id)
    if branch is None or branch.business_id != user.business_id:
        raise AppError(404, "not_found", "Location not found.")
    if open_only and not branch.is_active:
        raise AppError(409, "location_closed", f"{branch.name} is closed.")
    return branch


async def must_work_at(session: AsyncSession, user: User, branch: Branch) -> None:
    from app.modules.registers.service import works_at

    if not await works_at(session, user, branch.id):
        raise AppError(403, "not_this_location", f"You aren't set up to work at {branch.name}.")


async def names(session: AsyncSession, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    wanted = {i for i in ids if i}
    if not wanted:
        return {}
    return dict((await session.execute(select(User.id, User.name).where(User.id.in_(wanted)))).all())
