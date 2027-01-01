"""Sales a register made while the internet was down, sent when it is back.

The money is already in the drawer and the customer is gone, so a sale is kept as it was made, even when
the price has changed since or the stock has run out. What doesn't fit is written on the sale (`review`)
for the owner. Only a sale that doesn't add up, or belongs to another shop, is refused.

The device makes the sale's id, so sending it again (the answer was lost) never makes a second sale.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.deps import ensure_active
from app.modules.auth.models import User
from app.modules.business.models import Branch, Business
from app.modules.catalog.models import Product, Variant
from app.modules.inventory.service import change_stock
from app.modules.offers.models import Offer, SaleOffer
from app.modules.offline.schemas import OfflineLine, OfflineSale, OfflineSaleResult, OfflineSalesOut
from app.modules.registers.models import DrawerSession, Register
from app.modules.registers.service import register_of_device, works_at
from app.modules.sales.models import Sale, SaleLine, SalePayment
from app.modules.sales.schemas import CartIn, CartLine, LineModifier, PickedModifier
from app.modules.sales.service import ZERO, build_cart, cents, format_code, next_number, rules_of
from app.modules.team.permissions import can

# How long the app may sell without the internet; later than this is still kept, with a note.
OFFLINE_DAYS = 3
CLOCK_SLACK = timedelta(minutes=10)
MOST_ROUNDING = Decimal("0.05")
TRIES = 3


class Refused(Exception):
    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


# ---------- receipt numbers ----------


async def receipt_prefix(session: AsyncSession, register_id: uuid.UUID) -> str:
    """ "C2-": this register's own numbers, so two registers offline never print the same one."""
    for _ in range(TRIES):
        register = await session.get(Register, register_id, populate_existing=True)
        assert register is not None
        if register.offline_no is not None:
            return f"C{register.offline_no}-"
        last = await session.scalar(
            select(func.max(Register.offline_no)).where(Register.business_id == register.business_id)
        )
        register.offline_no = (last or 0) + 1
        try:
            await session.commit()
        except IntegrityError:  # another register took it at the same moment
            await session.rollback()
    raise AppError(409, "try_again", "Please try again.")


async def next_receipt(session: AsyncSession, register_id: uuid.UUID, prefix: str) -> int:
    """The number after the last one that arrived, for an app that was installed again."""
    last = await session.scalar(
        select(func.max(Sale.offline_code)).where(
            Sale.register_id == register_id, Sale.offline_code.like(f"{prefix}%")
        )
    )
    return int(last.rsplit("-", 1)[1]) + 1 if last else 1


# ---------- one sale ----------


def _added(line: OfflineLine) -> Decimal:
    """What its modifiers cost, for one."""
    return sum((m.price * m.quantity for m in line.modifiers), ZERO)


def _add_up(sale: OfflineSale) -> tuple[Decimal, Decimal, Decimal]:
    """Subtotal, discount and tax; refused when the device's numbers don't add up."""
    subtotal = discount = tax = ZERO
    for line in sale.lines:
        gross = cents(line.unit_price * line.quantity)
        if _added(line) > line.unit_price:
            raise Refused(
                "wrong_total", f"What was added to {line.product_name} is more than its price with it."
            )
        if line.discount > gross:
            raise Refused("wrong_total", f"The discount on {line.product_name} is more than its price.")
        subtotal += gross
        discount += line.discount
        tax += line.tax
    if sum((o.amount for o in sale.offers), ZERO) > discount:
        raise Refused("wrong_total", "The offers are more than the discount.")
    if abs(sale.rounding) > MOST_ROUNDING:
        raise Refused("wrong_total", "Cash is rounded by a few cents at most.")
    total = subtotal - discount + tax + sale.tip + sale.rounding
    if total != sale.total:
        raise Refused("wrong_total", f"The lines, tax and tip add up to ${total}, not ${sale.total}.")
    if sale.tendered is not None and sale.tendered < sale.total:
        raise Refused("wrong_total", "The cash handed over is less than the total.")
    return subtotal, discount, tax


async def _drawer_at(session: AsyncSession, register: Register, at: datetime) -> DrawerSession | None:
    """The drawer the cash went into. One that closed by itself at night while the register was offline,
    and isn't counted yet, still holds it."""
    drawer: DrawerSession | None = await session.scalar(
        select(DrawerSession)
        .where(
            DrawerSession.register_id == register.id,
            DrawerSession.opened_at <= at,
            or_(
                DrawerSession.closed_at.is_(None),
                DrawerSession.closed_at >= at,
                DrawerSession.auto_closed & DrawerSession.counted_cash.is_(None),
            ),
        )
        .order_by(DrawerSession.opened_at.desc())
        .limit(1)
        .with_for_update()
    )
    return drawer


async def _compare(
    session: AsyncSession, cashier: User, branch: Branch, sale: OfflineSale, at: datetime
) -> list[tuple[str, str]]:
    """What the shop's settings would have made of the same cart."""
    cart = CartIn(
        lines=[
            CartLine(
                variant_id=x.variant_id,
                quantity=x.quantity,
                discount=x.hand_discount,
                # Only looked at for an item whose price is typed.
                price=x.unit_price - _added(x) or None,
                modifiers=[
                    PickedModifier(modifier_id=m.modifier_id, quantity=m.quantity) for m in x.modifiers
                ],
            )
            for x in sale.lines
        ],
        discount=sale.hand_discount,
        tip=sale.tip,
    )
    rules = await rules_of(session, branch.business_id)
    try:
        quote = (await build_cart(session, cashier, branch, cart, rules, at=at)).quote
    except AppError as error:
        return [("not_as_here", error.message)]
    notes = []
    if quote.cash_total != sale.total:
        notes.append(
            ("other_total", f"Charged ${sale.total}; with the shop's prices now it is ${quote.cash_total}.")
        )
    if quote.needs_age_check and sale.age_check is None:
        notes.append(("no_age_check", "Sold without an ID check."))
    return notes


async def _keep(
    session: AsyncSession, business_id: uuid.UUID, register_id: uuid.UUID, data: OfflineSale
) -> OfflineSaleResult:
    known = await session.get(Sale, data.id)
    if known is not None:
        if known.business_id != business_id:
            raise Refused("bad_id", "Give this sale a new id.")
        return OfflineSaleResult(id=data.id, status="already", code=known.code)

    # Its own register may be deleted by now; the one the device is today takes the sale then.
    register = await session.get(Register, data.register_id) or await session.get(Register, register_id)
    branch = await session.get(Branch, data.branch_id)
    if (
        register is None
        or branch is None
        or register.business_id != business_id
        or branch.business_id != business_id
    ):
        raise Refused("other_shop", "This sale was made at another shop.")
    subtotal, discount, tax = _add_up(data)

    notes: list[tuple[str, str]] = []
    if data.register_id != register_id:
        notes.append(("other_register", "Made before this device was set up as another register."))
    now = datetime.now(UTC)
    at = _utc(data.sold_at).astimezone(UTC)
    if at > now + CLOCK_SLACK or at < _utc(register.created_at) - CLOCK_SLACK:
        notes.append(("wrong_clock", f"The device's clock said {at:%Y-%m-%d %H:%M} UTC."))
        at = now
    elif at > now:
        at = now
    elif now - at > timedelta(days=OFFLINE_DAYS):
        notes.append(("late", f"Arrived more than {OFFLINE_DAYS} days after it was made."))

    cashier = await session.get(User, data.user_id)
    if cashier is None or cashier.business_id != business_id:
        cashier = None
        notes.append(("no_cashier", "The person who made it is no longer in the shop."))
    else:
        if (
            not cashier.is_active
            or not await can(session, cashier, "sales.sell")
            or not await works_at(session, cashier, branch.id)
        ):
            notes.append(("not_allowed", f"{cashier.name} isn't allowed to sell here now."))
        by_hand = data.hand_discount is not None or any(x.hand_discount is not None for x in data.lines)
        if by_hand and not await can(session, cashier, "sales.discount"):
            notes.append(("discount", f"{cashier.name} gave a discount without permission."))
        notes += await _compare(session, cashier, branch, data, at)

    drawer = await _drawer_at(session, register, at)
    if drawer is None:
        notes.append(("no_drawer", "No cash drawer was started at that time, so no drawer counts it."))
    elif drawer.closed_at is not None and drawer.expected_cash is not None:
        # The cash was there when it was counted.
        drawer.expected_cash += data.total
        if drawer.counted_cash is not None:
            notes.append(("drawer_ended", "Its drawer was already counted; what it should hold was raised."))

    rules = await rules_of(session, business_id)
    business = await session.get(Business, business_id)
    assert business is not None
    fmt = rules.numbering.sale
    number = await next_number(session, business_id, "sale", fmt)
    sale = Sale(
        id=data.id,
        business_id=business_id,
        kind="sale",
        number=number,
        code=format_code(fmt, number, at.astimezone(ZoneInfo(business.timezone)).year),
        offline_code=data.receipt,
        synced_at=now,
        review=[{"code": code, "message": message} for code, message in notes] or None,
        created_at=at,
        branch_id=branch.id,
        register_id=register.id,
        drawer_id=drawer.id if drawer else None,
        user_id=cashier.id if cashier else None,
        subtotal=subtotal,
        discount=discount,
        tax=tax,
        tip=data.tip,
        rounding=data.rounding,
        total=data.total,
        taxes=[{"name": t.name, "amount": str(t.amount)} for t in data.taxes],
        age_check=data.age_check,
        note=data.note,
    )
    session.add(sale)
    await session.flush()
    await _parts(session, sale, data)
    cash = next((m.name for m in rules.payments.methods if m.key == "cash"), "Cash")
    session.add(
        SalePayment(
            sale_id=sale.id,
            method="cash",
            name=cash,
            amount=data.total,
            tendered=data.tendered,
            change=(data.tendered - data.total) if data.tendered is not None else ZERO,
            created_at=at,
        )
    )
    await session.commit()
    return OfflineSaleResult(id=sale.id, status="saved", code=sale.code, review=[code for code, _ in notes])


async def _parts(session: AsyncSession, sale: Sale, data: OfflineSale) -> None:
    """Lines (with stock) and offers."""
    found: dict[uuid.UUID, Any] = {
        variant.id: (variant, product)
        for variant, product in await session.execute(
            select(Variant, Product)
            .join(Product, Product.id == Variant.product_id)
            .where(
                Variant.business_id == sale.business_id, Variant.id.in_({x.variant_id for x in data.lines})
            )
        )
    }
    offers = set(
        await session.scalars(
            select(Offer.id).where(
                Offer.business_id == sale.business_id, Offer.id.in_({o.offer_id for o in data.offers})
            )
        )
    )
    for i, offer in enumerate(data.offers):
        session.add(
            SaleOffer(
                sale_id=sale.id,
                offer_id=offer.offer_id if offer.offer_id in offers else None,
                name=offer.name,
                amount=offer.amount,
                sort_order=i,
            )
        )
    for i, line in enumerate(data.lines):
        # Deleted since: the line keeps the words that were printed.
        variant, product = found.get(line.variant_id, (None, None))
        session.add(
            SaleLine(
                sale_id=sale.id,
                variant_id=variant.id if variant else None,
                product_name=line.product_name,
                variant_name=line.variant_name,
                sku=variant.sku if variant else None,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount=line.discount,
                tax=line.tax,
                total=cents(line.unit_price * line.quantity) - line.discount,
                cost=variant.cost if variant else None,
                sort_order=i,
                modifiers=[
                    LineModifier(name=m.name, price=m.price, quantity=m.quantity).model_dump(mode="json")
                    for m in line.modifiers
                ]
                or None,
                is_revenue=product.is_revenue if product else True,
            )
        )
        if variant is not None and product.track_stock:
            await change_stock(
                session,
                business_id=sale.business_id,
                variant_id=variant.id,
                branch_id=sale.branch_id,
                reason="sale",
                user_id=sale.user_id,
                change=-line.quantity,
                note=sale.code,
            )


# ---------- all of them ----------


async def save_sales(session: AsyncSession, token: str | None, sales: list[OfflineSale]) -> OfflineSalesOut:
    register = await register_of_device(session, token)
    ensure_active(await session.get(Business, register.business_id))
    register.last_seen_at = datetime.now(UTC)
    await session.commit()
    business_id, register_id = register.business_id, register.id
    results = {}
    for data in sorted(sales, key=lambda s: _utc(s.sold_at)):
        for attempt in range(1, TRIES + 1):
            try:
                results[data.id] = await _keep(session, business_id, register_id, data)
                break
            except Refused as no:
                await session.rollback()
                results[data.id] = OfflineSaleResult(
                    id=data.id, status="refused", reason=no.reason, message=no.message
                )
                break
            except IntegrityError:
                # The same sale sent twice at once, or another sale took the number: look again.
                await session.rollback()
                if attempt == TRIES:
                    results[data.id] = OfflineSaleResult(
                        id=data.id, status="retry", reason="busy", message="Send it again."
                    )
    return OfflineSalesOut(results=[results[s.id] for s in sales])
