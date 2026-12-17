"""Expiry batches (lots): add them when stock comes in, take them first-expiring-first when it goes."""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.inventory.models import StockLot

ZERO = Decimal(0)


@dataclass
class LotPart:
    expires_on: date
    lot_code: str | None
    quantity: Decimal

    def as_json(self) -> dict[str, str | None]:
        return {
            "expires_on": self.expires_on.isoformat(),
            "lot_code": self.lot_code,
            "quantity": str(self.quantity),
        }

    @classmethod
    def from_json(cls, data: dict[str, str | None]) -> LotPart:
        return cls(
            date.fromisoformat(str(data["expires_on"])), data.get("lot_code"), Decimal(str(data["quantity"]))
        )


async def add_lot(
    session: AsyncSession,
    *,
    business_id: uuid.UUID,
    branch_id: uuid.UUID,
    variant_id: uuid.UUID,
    part: LotPart,
) -> None:
    """Add to the batch with the same expiry and code here, or start one."""
    if part.quantity <= 0:
        return
    code = (part.lot_code or "").strip() or None
    query = select(StockLot).where(
        StockLot.branch_id == branch_id,
        StockLot.variant_id == variant_id,
        StockLot.expires_on == part.expires_on,
    )
    query = query.where(StockLot.lot_code.is_(None) if code is None else StockLot.lot_code == code)
    lot = await session.scalar(query.limit(1))
    if lot is None:
        session.add(
            StockLot(
                business_id=business_id,
                branch_id=branch_id,
                variant_id=variant_id,
                lot_code=code,
                expires_on=part.expires_on,
                quantity=part.quantity,
            )
        )
    else:
        lot.quantity = Decimal(lot.quantity) + part.quantity


async def take_lots(
    session: AsyncSession, *, branch_id: uuid.UUID, variant_id: uuid.UUID, quantity: Decimal
) -> list[LotPart]:
    """Take `quantity` from the batches here, the one that expires first first. Returns what was taken."""
    taken: list[LotPart] = []
    if quantity <= 0:
        return taken
    lots = await session.scalars(
        select(StockLot)
        .where(StockLot.branch_id == branch_id, StockLot.variant_id == variant_id, StockLot.quantity > 0)
        .order_by(StockLot.expires_on, StockLot.created_at)
    )
    left = quantity
    for lot in lots:
        if left <= 0:
            break
        part = min(Decimal(lot.quantity), left)
        lot.quantity = Decimal(lot.quantity) - part
        left -= part
        taken.append(LotPart(lot.expires_on, lot.lot_code, part))
    return taken


async def trim_to(
    session: AsyncSession, *, branch_id: uuid.UUID, variant_id: uuid.UUID, on_hand: Decimal
) -> None:
    """Batches can't add up to more than is on hand: drop the extra from the latest-expiring ones."""
    lots = list(
        await session.scalars(
            select(StockLot)
            .where(StockLot.branch_id == branch_id, StockLot.variant_id == variant_id, StockLot.quantity > 0)
            .order_by(StockLot.expires_on.desc(), StockLot.created_at.desc())
        )
    )
    extra = sum((Decimal(lot.quantity) for lot in lots), ZERO) - max(on_hand, ZERO)
    for lot in lots:
        if extra <= 0:
            break
        part = min(Decimal(lot.quantity), extra)
        lot.quantity = Decimal(lot.quantity) - part
        extra -= part


def first_part(parts: list[LotPart], quantity: Decimal) -> list[LotPart]:
    """The first `quantity` of these parts (earliest expiry first): what arrived of a short delivery."""
    out: list[LotPart] = []
    left = quantity
    for part in sorted(parts, key=lambda p: p.expires_on):
        if left <= 0:
            break
        take = min(part.quantity, left)
        out.append(LotPart(part.expires_on, part.lot_code, take))
        left -= take
    return out
