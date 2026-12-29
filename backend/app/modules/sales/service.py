"""Ring up a sale on a register, take payment, check ID, move stock and cash; returns and receipts.

Prices, discounts and taxes are always worked out here (the screen asks for a quote), so a sale is
charged exactly what the shop's settings say, whatever the device shows.
"""

import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.addons.service import REWARDS, TIPS, require_addon
from app.modules.auth.models import User
from app.modules.business.models import Branch, Business
from app.modules.catalog.models import PriceListPrice, Product, ProductBranch, Unit, Variant
from app.modules.catalog.modifiers import of_products as modifiers_of
from app.modules.catalog.pricing import location_prices
from app.modules.catalog.schemas import ModifierPick, VariantHit
from app.modules.catalog.service import can_be_sold, variant_hits
from app.modules.customers.models import Customer
from app.modules.inventory.models import StockLevel
from app.modules.inventory.service import change_stock, variant_name
from app.modules.offers import engine as offer_engine
from app.modules.offers import service as offer_service
from app.modules.offers.models import Offer, SaleOffer
from app.modules.registers import approval
from app.modules.registers.models import DrawerSession, Register
from app.modules.registers.service import device_register, works_at
from app.modules.rewards.service import add_points, earned_on, reward_value, rewards_on
from app.modules.rewards.service import settings_of as reward_settings
from app.modules.sales.models import Sale, SaleLine, SalePayment
from app.modules.sales.schemas import (
    AgeCheckIn,
    CartIn,
    CheckoutIn,
    Discount,
    LineModifier,
    OfferPart,
    PaymentIn,
    PaymentOut,
    PickedModifier,
    Quote,
    QuoteLine,
    ReceiptShop,
    ReturnIn,
    SaleLineOut,
    SaleOut,
    SalePage,
    SaleRow,
    TaxPart,
)
from app.modules.shop_settings.models import ShopSettings, TaxRate, TaxRateBranch
from app.modules.shop_settings.schemas import (
    AgeCheckSettings,
    NumberFormat,
    NumberingSettings,
    PaymentSettings,
    ReceiptSettings,
)
from app.modules.team.permissions import can

CENT = Decimal("0.01")
NICKEL = Decimal("0.05")
ZERO = Decimal(0)


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def to_nickel(value: Decimal) -> Decimal:
    return (value / NICKEL).quantize(Decimal(1), rounding=ROUND_HALF_UP) * NICKEL


# ---------- Settings ----------


@dataclass
class Rules:
    payments: PaymentSettings
    age: AgeCheckSettings
    receipt: ReceiptSettings
    numbering: NumberingSettings


async def rules_of(session: AsyncSession, business_id: uuid.UUID) -> Rules:
    row = await session.get(ShopSettings, business_id)
    return Rules(
        payments=PaymentSettings.model_validate((row.payments if row else None) or {}),
        age=AgeCheckSettings.model_validate((row.age_check if row else None) or {}),
        receipt=ReceiptSettings.model_validate((row.receipt if row else None) or {}),
        numbering=NumberingSettings.model_validate((row.numbering if row else None) or {}),
    )


def format_code(fmt: NumberFormat, number: int, year: int) -> str:
    middle = f"{year}-" if fmt.include_year else ""
    return f"{fmt.prefix}{middle}{str(number).zfill(fmt.digits)}"


async def next_number(session: AsyncSession, business_id: uuid.UUID, kind: str, fmt: NumberFormat) -> int:
    current = await session.scalar(
        select(func.max(Sale.number)).where(Sale.business_id == business_id, Sale.kind == kind)
    )
    return max(int(current or 0) + 1, fmt.next_number)


# ---------- The register this is rung up on ----------


async def _register(session: AsyncSession, user: User, token: str | None) -> Register:
    register = await device_register(session, user, token)
    if not await works_at(session, user, register.branch_id):
        raise AppError(403, "not_this_location", "You aren't set up to work at this location.")
    return register


async def _open_drawer(session: AsyncSession, register: Register) -> DrawerSession:
    drawer = await session.scalar(select(DrawerSession).where(DrawerSession.open_register_id == register.id))
    if drawer is None:
        raise AppError(409, "drawer_closed", "Start the cash drawer on this register to take or give cash.")
    return drawer


# ---------- Pricing and tax ----------


@dataclass
class Priced:
    variant: Variant
    product: Product
    quantity: Decimal
    unit_price: Decimal
    gross: Decimal
    discount: Decimal = ZERO
    tax: Decimal = ZERO
    on_hand: Decimal | None = None
    # The item alone, without its modifiers: automatic discounts and price lists are on this.
    base_price: Decimal = ZERO
    modifiers: list[LineModifier] = field(default_factory=list)
    receipt_name: str | None = None
    offers: list[str] = field(default_factory=list)  # automatic discounts it got
    parts: dict[str, Decimal] = field(default_factory=dict)  # tax name -> amount (added and included)

    @property
    def age_restricted(self) -> bool:
        return self.product.age_restricted or self.variant.age_restricted

    @property
    def net(self) -> Decimal:
        return self.gross - self.discount


async def rates_at(session: AsyncSession, business_id: uuid.UUID, branch_id: uuid.UUID) -> list[TaxRate]:
    here = select(TaxRateBranch.tax_rate_id).where(TaxRateBranch.branch_id == branch_id)
    found = await session.scalars(
        select(TaxRate)
        .where(
            TaxRate.business_id == business_id,
            TaxRate.is_active,
            or_(TaxRate.all_locations, TaxRate.id.in_(here)),
        )
        .order_by(TaxRate.kind, TaxRate.name)
    )
    return list(found)


def _tax_line(line: Priced, rates: list[TaxRate], exempt: bool) -> None:
    """Tax for one line. Percent taxes are on the price after discounts; excise per unit or per ml
    on the quantity. Tax included in the price is shown on the receipt but not added."""
    ids = line.product.tax_ids
    mine = [r for r in rates if (ids is None or str(r.id) in ids) and not (exempt and r.kind == "sales")]
    added = ZERO
    included_percent = [r for r in mine if r.rate_type == "percent" and r.included_in_price]
    for rate in mine:
        if rate.rate_type == "percent":
            if rate.included_in_price:
                continue
            amount = cents(line.net * rate.rate / 100)
        elif rate.rate_type == "per_unit":
            amount = cents(rate.rate * line.quantity)
        else:  # per_ml
            amount = cents(rate.rate * (line.variant.volume_ml or ZERO) * line.quantity)
        if amount <= 0:
            continue
        line.parts[rate.name] = line.parts.get(rate.name, ZERO) + amount
        if not rate.included_in_price:
            added += amount
    if included_percent and line.net > 0:
        total_rate = sum((r.rate for r in included_percent), ZERO)
        inside = line.net - line.net / (1 + total_rate / 100)
        for rate in included_percent:
            amount = cents(inside * rate.rate / total_rate)
            if amount > 0:
                line.parts[rate.name] = line.parts.get(rate.name, ZERO) + amount
    line.tax = added


def _off(discount: Discount | None, base: Decimal) -> Decimal:
    if discount is None or discount.value <= 0 or base <= 0:
        return ZERO
    amount = base * discount.value / 100 if discount.kind == "percent" else discount.value
    return min(cents(amount), base)


@dataclass
class Cart:
    branch: Branch
    customer: Customer | None
    lines: list[Priced]
    quote: Quote
    # A cashier gave a discount by hand (automatic ones need no approval).
    discounted: bool
    offers: list[tuple[Offer, Decimal]]


async def _give_offers(
    session: AsyncSession, branch: Branch, customer: Customer | None, lines: list[Priced], at: datetime | None
) -> list[tuple[Offer, Decimal]]:
    """Take the shop's automatic discounts off the lines. Not on a line the cashier discounted by hand,
    nor for customers with their own price list (wholesale, staff)."""
    if customer is not None and customer.price_list_id:
        return []
    offers = await offer_service.running(session, branch.business_id, branch.id, at)
    if not offers:
        return []
    covers = await offer_service.covers(session, branch.business_id, offers)
    items = [
        offer_engine.Item(
            price=line.base_price,
            quantity=line.quantity,
            offers=set()
            if line.discount > 0
            else {
                place
                for place, ids in enumerate(covers)
                if ids is None or str(line.product.id) in ids or str(line.product.category_id) in ids
            },
        )
        for line in lines
    ]
    given: dict[int, Decimal] = {}
    for (i, place), amount in offer_engine.apply(items, offers).items():
        amount = min(amount, lines[i].net)
        if amount > 0:
            lines[i].discount += amount
            lines[i].offers.append(offers[place].name)
            given[place] = given.get(place, ZERO) + amount
    return [(offers[place], amount) for place, amount in sorted(given.items())]


def _modifiers(
    label: str, picked: list[PickedModifier], groups: list[ModifierPick], *, now: bool
) -> list[LineModifier]:
    """What was picked, in the shop's order. `now` = also check what can be sold at the moment."""
    left: dict[uuid.UUID, int] = {}
    for pick in picked:
        left[pick.modifier_id] = left.get(pick.modifier_id, 0) + pick.quantity
    found = []
    for group in groups:
        count = 0
        for modifier in group.modifiers:
            quantity = left.pop(modifier.id, 0)
            if not quantity:
                continue
            if now and not modifier.available:
                raise AppError(409, "not_available", f"{modifier.name} isn't available now.")
            count += quantity
            found.append(
                LineModifier(
                    name=modifier.name,
                    receipt_name=modifier.alternate_name,
                    price=modifier.price,
                    quantity=quantity,
                )
            )
        # Nothing left to pick from: the item can still be sold.
        if count < group.min_required and any(m.available for m in group.modifiers):
            raise AppError(
                422, "modifiers_needed", f"Pick at least {group.min_required} from {group.name} for {label}."
            )
        if group.max_allowed is not None and count > group.max_allowed:
            raise AppError(
                422, "too_many_modifiers", f"Pick at most {group.max_allowed} from {group.name} for {label}."
            )
    if left:
        raise AppError(422, "bad_modifier", f"Something added to {label} is no longer offered with it.")
    return found


async def build_cart(
    session: AsyncSession,
    user: User,
    branch: Branch,
    data: CartIn,
    rules: Rules,
    at: datetime | None = None,
) -> Cart:
    """`at`: offers as they were at that time (a sale made offline); None = now."""
    customer = None
    if data.customer_id:
        customer = await session.get(Customer, data.customer_id)
        if customer is None or customer.business_id != user.business_id:
            raise AppError(404, "not_found", "Customer not found.")
    ids = list(dict.fromkeys(line.variant_id for line in data.lines))
    rows = await session.execute(
        select(Variant, Product)
        .join(Product, Product.id == Variant.product_id)
        .where(Variant.business_id == user.business_id, Variant.id.in_(ids))
    )
    found = {variant.id: (variant, product) for variant, product in rows}
    elsewhere = set(
        await session.scalars(
            select(ProductBranch.product_id).where(
                ProductBranch.branch_id == branch.id,
                ProductBranch.product_id.in_({p.id for _, p in found.values()}),
            )
        )
    )
    decimals = {
        unit_id: allow
        for unit_id, allow in await session.execute(
            select(Unit.id, Unit.allow_decimal).where(Unit.business_id == user.business_id)
        )
    }
    prices = await location_prices(session, user.business_id, branch.id, ids)
    if customer is not None and customer.price_list_id:
        prices |= {
            v: p
            for v, p in await session.execute(
                select(PriceListPrice.variant_id, PriceListPrice.price).where(
                    PriceListPrice.price_list_id == customer.price_list_id, PriceListPrice.variant_id.in_(ids)
                )
            )
        }
    stock = dict(
        (
            await session.execute(
                select(StockLevel.variant_id, StockLevel.quantity).where(
                    StockLevel.branch_id == branch.id, StockLevel.variant_id.in_(ids)
                )
            )
        ).all()
    )

    groups = await modifiers_of(session, user.business_id, {p.id for _, p in found.values()})
    now = at is None

    lines: list[Priced] = []
    discounted = False
    for item in data.lines:
        pair = found.get(item.variant_id)
        if pair is None:
            raise AppError(404, "not_found", "An item in the cart was not found.")
        variant, product = pair
        label = " ".join(filter(None, [product.name, variant_name(list(variant.option_values or []))]))
        if not (variant.is_active and product.is_active):
            raise AppError(409, "not_for_sale", f"{label} is no longer sold.")
        if not product.all_locations and product.id not in elsewhere:
            raise AppError(409, "not_sold_here", f"{label} isn't sold at {branch.name}.")
        allow = decimals.get(product.unit_id, False) if product.unit_id else False
        if not allow and item.quantity != item.quantity.to_integral_value():
            raise AppError(422, "whole_numbers", f"{label} is sold in whole numbers.")
        on_hand = Decimal(stock.get(variant.id) or 0)
        if now and not can_be_sold(product, variant, on_hand):
            why = "is sold out" if variant.available else "isn't available now"
            raise AppError(409, "not_available", f"{label} {why}.")
        base_price = Decimal(prices.get(variant.id, variant.price))
        if product.variable_price:
            if item.price is None:
                raise AppError(422, "price_needed", f"Type the price of {label}.")
            base_price = item.price
        elif item.price is not None and now:
            raise AppError(
                422, "fixed_price", f"The price of {label} can't be typed. Give a discount instead."
            )
        added = _modifiers(label, item.modifiers, groups.get(product.id, []), now=now)
        price = base_price + sum((m.price * m.quantity for m in added), ZERO)
        gross = cents(price * item.quantity)
        line = Priced(
            variant=variant,
            product=product,
            quantity=item.quantity,
            unit_price=price,
            gross=gross,
            on_hand=on_hand if product.track_stock else None,
            base_price=base_price,
            modifiers=added,
            receipt_name=product.alternate_name if rules.receipt.use_alternate_names else None,
        )
        line.discount = _off(item.discount, gross)
        discounted = discounted or line.discount > 0
        lines.append(line)

    offers = await _give_offers(session, branch, customer, lines, at)

    # A discount on the whole cart is shared over the lines by what each costs.
    base = sum((line.net for line in lines), ZERO)
    whole = _off(data.discount, base)
    if whole > 0:
        discounted = True
        _share(lines, whole)

    # Reward points: spent as money off the whole cart (no manager approval needed).
    points_on = customer is not None and await rewards_on(session, user.business_id)
    reward_rules = await reward_settings(session, user.business_id) if points_on else None
    reward = ZERO
    if data.redeem_points:
        if customer is None:
            raise AppError(422, "no_customer", "Add the customer to use their reward points.")
        await require_addon(session, user.business_id, REWARDS)
        assert reward_rules is not None
        if data.redeem_points % reward_rules.reward_points:
            raise AppError(422, "points_step", f"Points are spent {reward_rules.reward_points} at a time.")
        if data.redeem_points > customer.points:
            raise AppError(422, "too_few_points", f"{_person(customer)} has {customer.points} points.")
        reward = reward_value(data.redeem_points, reward_rules)
        if reward > sum((line.net for line in lines), ZERO):
            raise AppError(422, "reward_too_big", "That reward is more than the sale. Use fewer points.")
        _share(lines, reward)

    rates = await rates_at(session, user.business_id, branch.id)
    exempt = bool(customer and customer.tax_exempt)
    parts: dict[str, Decimal] = {}
    for line in lines:
        _tax_line(line, rates, exempt)
        for name, amount in line.parts.items():
            parts[name] = parts.get(name, ZERO) + amount

    tips = rules.payments.tips
    if data.tip > 0 and not tips.enabled:
        raise AppError(422, "tips_off", "Tips are turned off in Settings > Payments.")
    if data.tip > 0:
        await require_addon(session, user.business_id, TIPS)
    subtotal = sum((line.gross for line in lines), ZERO)
    discount = sum((line.discount for line in lines), ZERO)
    tax = sum((line.tax for line in lines), ZERO)
    total = subtotal - discount + tax + data.tip
    cash_total = to_nickel(total) if rules.payments.cash_rounding == "nickel" else total
    earned = earned_on(subtotal - discount, reward_rules) if reward_rules else 0
    restricted = any(line.age_restricted for line in lines)
    age = rules.age
    # Items can have their own age; everything else goes by the shop's.
    minimum_age = max(
        [line.product.minimum_age or age.minimum_age for line in lines if line.age_restricted]
        + ([age.minimum_age] if age.when == "every_sale" or not restricted else [])
    )
    # "Known" customers were checked against the shop's age, not a higher one.
    known = bool(
        customer
        and customer.id_checked_at
        and age.remember_verified_customers
        and minimum_age <= age.minimum_age
    )
    needs_age = age.enabled and (age.when == "every_sale" or restricted) and not known
    quote = Quote(
        lines=[
            QuoteLine(
                variant_id=line.variant.id,
                product_name=line.product.name,
                variant_name=variant_name(list(line.variant.option_values or [])),
                sku=line.variant.sku,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount=line.discount,
                tax=line.tax,
                total=line.net,
                age_restricted=line.age_restricted,
                track_stock=line.product.track_stock,
                on_hand=line.on_hand,
                offers=line.offers,
                modifiers=line.modifiers,
                minimum_age=(line.product.minimum_age or age.minimum_age) if line.age_restricted else None,
            )
            for line in lines
        ],
        subtotal=subtotal,
        discount=discount,
        offers=[OfferPart(name=offer.name, amount=amount) for offer, amount in offers],
        tax=tax,
        taxes=[TaxPart(name=n, amount=a) for n, a in parts.items()],
        tip=data.tip,
        total=total,
        cash_total=cash_total,
        needs_age_check=needs_age,
        minimum_age=minimum_age,
        customer_name=_person(customer),
        rewards_on=points_on,
        points_balance=customer.points if points_on and customer else None,
        points_used=data.redeem_points,
        reward=reward,
        points_earned=earned,
    )
    return Cart(
        branch=branch, customer=customer, lines=lines, quote=quote, discounted=discounted, offers=offers
    )


def _share(lines: list[Priced], amount: Decimal) -> None:
    """Share money off the whole cart over the lines by what each still costs."""
    base = sum((line.net for line in lines), ZERO)
    if amount <= 0 or base <= 0:
        return
    left = amount
    for i, line in enumerate(lines):
        share = left if i == len(lines) - 1 else min(cents(amount * line.net / base), left)
        line.discount += share
        left -= share


def _person(customer: Customer | None) -> str | None:
    if customer is None:
        return None
    name = " ".join(filter(None, [customer.first_name, customer.last_name]))
    return name or customer.phone or customer.email or "Customer"


async def open_branch(session: AsyncSession, register: Register) -> Branch:
    branch = await session.get(Branch, register.branch_id)
    if branch is None or not branch.is_active:
        raise AppError(409, "location_closed", "This register's location is closed.")
    return branch


async def _can_sell(session: AsyncSession, user: User) -> None:
    if not await can(session, user, "sales.sell"):
        raise AppError(403, "forbidden", "You don't have permission to make sales.")


async def quote(session: AsyncSession, user: User, token: str | None, data: CartIn) -> Quote:
    await _can_sell(session, user)
    register = await _register(session, user, token)
    rules = await rules_of(session, user.business_id)
    return (await build_cart(session, user, await open_branch(session, register), data, rules)).quote


QUICK_ITEMS = 24
QUICK_DAYS = 60


async def quick_items(session: AsyncSession, user: User, token: str | None) -> list[VariantHit]:
    """Buttons on the Sell screen: what this location sold most lately, then other items to fill up."""
    await _can_sell(session, user)
    register = await _register(session, user, token)
    branch_id = register.branch_id
    sold = func.sum(SaleLine.quantity - SaleLine.returned)
    top = await session.execute(
        select(SaleLine.variant_id, sold)
        .join(Sale, Sale.id == SaleLine.sale_id)
        .where(
            Sale.branch_id == branch_id,
            Sale.kind == "sale",
            Sale.created_at >= datetime.now(UTC) - timedelta(days=QUICK_DAYS),
            SaleLine.variant_id.is_not(None),
        )
        .group_by(SaleLine.variant_id)
        .having(sold > 0)
        .order_by(sold.desc(), SaleLine.variant_id)
        # A few more than shown: some may be switched off by now.
        .limit(QUICK_ITEMS * 2)
    )
    rank = {variant_id: place for place, (variant_id, _) in enumerate(top)}
    sold_here = or_(
        Product.all_locations,
        Product.id.in_(select(ProductBranch.product_id).where(ProductBranch.branch_id == branch_id)),
    )
    best = await variant_hits(
        session,
        user.business_id,
        branch_id,
        where=[Variant.id.in_(rank), sold_here, Product.show_on_pos.is_(True)],
        order_by=[Variant.id],
        limit=len(rank),
    )
    best = sorted(best, key=lambda hit: rank[hit.variant_id])[:QUICK_ITEMS]
    if len(best) == QUICK_ITEMS:
        return best
    # New shop, or few sales yet: one button for each other product.
    first = (
        select(func.min(Variant.sort_order))
        .where(Variant.product_id == Product.id, Variant.is_active)
        .correlate(Product)
        .scalar_subquery()
    )
    rest = await variant_hits(
        session,
        user.business_id,
        branch_id,
        where=[
            Variant.sort_order == first,
            Product.id.not_in({hit.product_id for hit in best}),
            sold_here,
            Product.show_on_pos.is_(True),
        ],
        order_by=[func.lower(Product.name), Variant.id],
        limit=QUICK_ITEMS - len(best),
    )
    return best + rest


# ---------- ID check ----------

_DBB = re.compile(r"DBB(\d{8})")


def _birth_from_license(text: str) -> date | None:
    """US licenses (AAMVA PDF417): DBB is the date of birth, MMDDYYYY (Canada uses YYYYMMDD)."""
    match = _DBB.search(text)
    if not match:
        return None
    digits = match.group(1)
    for parts in ((digits[4:], digits[:2], digits[2:4]), (digits[:4], digits[4:6], digits[6:])):
        try:
            return date(int(parts[0]), int(parts[1]), int(parts[2]))
        except ValueError:
            continue
    return None


def _age_on(birth: date, today: date) -> int:
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def check_age(rules: AgeCheckSettings, data: AgeCheckIn | None, today: date, minimum: int) -> int:
    """The customer's age; an error when they are too young or it wasn't checked."""
    if data is None:
        raise AppError(428, "age_check_needed", f"Check the customer's ID: {minimum}+ only.")
    if data.method == "entered" and not rules.allow_manual_entry:
        raise AppError(422, "scan_id", "Scan the ID. Typing the date of birth is turned off.")
    birth = (
        _birth_from_license(data.license) if data.method == "scanned" and data.license else data.birth_date
    )
    if birth is None:
        raise AppError(422, "no_birth_date", "Couldn't read a date of birth. Scan again or type it in.")
    if birth > today or birth.year < 1900:
        raise AppError(422, "no_birth_date", "That date of birth isn't right.")
    years = _age_on(birth, today)
    if years < minimum:
        raise AppError(422, "too_young", f"Under {minimum}. This sale can't go ahead.")
    return years


# ---------- Payments ----------


def _take_payments(
    rules: PaymentSettings, payments: list[PaymentIn], due: Decimal, *, refund: bool = False
) -> list[SalePayment]:
    names = {m.key: m.name for m in rules.methods if m.enabled}
    out: list[SalePayment] = []
    for p in payments:
        if p.method not in names:
            raise AppError(422, "payment_method", "That payment method is turned off.")
        if p.amount <= 0:
            raise AppError(422, "payment_amount", "Each payment needs an amount.")
        change = ZERO
        if p.tendered is not None:
            if p.method != "cash" or refund:
                raise AppError(422, "payment_amount", "Only cash taken in has an amount handed over.")
            if p.tendered < p.amount:
                raise AppError(422, "not_enough_cash", "The cash handed over is less than the amount.")
            change = p.tendered - p.amount
        out.append(
            SalePayment(
                method=p.method,
                name=names[p.method],
                amount=p.amount,
                tendered=p.tendered,
                change=change,
                reference=p.reference,
            )
        )
    paid = sum((p.amount for p in out), ZERO)
    if paid != due:
        word = "refund" if refund else "payments"
        raise AppError(422, "payments_dont_match", f"The {word} add up to ${paid}, not ${due}.")
    return out


# ---------- Checkout ----------


async def checkout(session: AsyncSession, user: User, token: str | None, data: CheckoutIn) -> SaleOut:
    await _can_sell(session, user)
    register = await _register(session, user, token)
    branch = await open_branch(session, register)
    rules = await rules_of(session, user.business_id)
    cart = await build_cart(session, user, branch, data, rules)
    q = cart.quote

    approved_by = None
    if cart.discounted and not await can(session, user, "sales.discount"):
        approved_by = await _approve(session, user, register, data.approval_pin, "A discount")

    business = await session.get(Business, user.business_id)
    tz = ZoneInfo(business.timezone if business else "America/New_York")
    now = datetime.now(UTC)
    age_check: str | None = None
    if q.needs_age_check:
        years = check_age(rules.age, data.age, now.astimezone(tz).date(), q.minimum_age)
        assert data.age is not None
        age_check = data.age.method
        # Remembered only when old enough for everything here, not just for an 18+ item.
        if cart.customer is not None and years >= rules.age.minimum_age:
            cart.customer.id_checked_at = now
    elif (
        cart.customer is not None
        and cart.customer.id_checked_at
        and any(line.age_restricted for line in cart.lines)
    ):
        age_check = "known"

    all_cash = all(p.method == "cash" for p in data.payments)
    due = q.cash_total if all_cash else q.total
    payments = _take_payments(rules.payments, data.payments, due)
    # Money taken on the card machine: each approved payment counts once, for its exact amount.
    from app.modules.terminals.service import card_words, claim

    card_payments = []
    for given, taken in zip(data.payments, payments, strict=True):
        if given.card_payment_id is None:
            continue
        if given.method != "card":
            raise AppError(422, "payment_method", "A card machine payment is paid by card.")
        card = await claim(session, user, register, given.card_payment_id, given.amount)
        taken.reference = card_words(card) or taken.reference
        card_payments.append(card)
    drawer = await _open_drawer(session, register) if any(p.method == "cash" for p in payments) else None

    fmt = rules.numbering.sale
    number = await next_number(session, user.business_id, "sale", fmt)
    sale = Sale(
        business_id=user.business_id,
        kind="sale",
        number=number,
        code=format_code(fmt, number, now.astimezone(tz).year),
        branch_id=branch.id,
        register_id=register.id,
        drawer_id=drawer.id if drawer else None,
        user_id=user.id,
        customer_id=cart.customer.id if cart.customer else None,
        subtotal=q.subtotal,
        discount=q.discount,
        tax=q.tax,
        tip=q.tip,
        rounding=due - q.total,
        total=due,
        taxes=[{"name": t.name, "amount": str(t.amount)} for t in q.taxes],
        age_check=age_check,
        approved_by_id=approved_by,
        note=data.note,
        points_used=q.points_used,
        points_earned=q.points_earned,
        reward=q.reward,
    )
    session.add(sale)
    await session.flush()
    if cart.customer is not None and (q.points_used or q.points_earned):
        buyer = await session.get(Customer, cart.customer.id, with_for_update=True)
        assert buyer is not None
        if q.points_used > buyer.points:
            raise AppError(409, "too_few_points", f"{_person(buyer)} now has {buyer.points} points.")
        add_points(session, buyer, -q.points_used, "spend", sale_id=sale.id, user_id=user.id)
        add_points(session, buyer, q.points_earned, "earn", sale_id=sale.id, user_id=user.id)
    for i, (offer, amount) in enumerate(cart.offers):
        session.add(
            SaleOffer(sale_id=sale.id, offer_id=offer.id, name=offer.name, amount=amount, sort_order=i)
        )
    for i, line in enumerate(cart.lines):
        session.add(
            SaleLine(
                sale_id=sale.id,
                variant_id=line.variant.id,
                product_name=line.product.name,
                variant_name=variant_name(list(line.variant.option_values or [])),
                sku=line.variant.sku,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount=line.discount,
                tax=line.tax,
                total=line.net,
                cost=line.variant.cost,
                sort_order=i,
                modifiers=[m.model_dump(mode="json") for m in line.modifiers] or None,
                receipt_name=line.receipt_name,
                is_revenue=line.product.is_revenue,
            )
        )
        if line.product.track_stock:
            await change_stock(
                session,
                business_id=user.business_id,
                variant_id=line.variant.id,
                branch_id=branch.id,
                reason="sale",
                user_id=user.id,
                change=-line.quantity,
                note=sale.code,
            )
    for p in payments:
        p.sale_id = sale.id
        session.add(p)
    for card in card_payments:
        card.sale_id = sale.id
    await session.commit()
    return await get_sale(session, user, sale.id)


async def _approve(
    session: AsyncSession, user: User, register: Register, pin: str | None, what: str
) -> uuid.UUID | None:
    return await approval.approve(session, user, register, needed=True, pin=pin, what=what)


# ---------- Returns ----------


async def return_sale(
    session: AsyncSession, user: User, token: str | None, sale_id: uuid.UUID, data: ReturnIn
) -> SaleOut:
    register = await _register(session, user, token)
    original = await _sale(session, user, sale_id)
    if original.kind != "sale":
        raise AppError(409, "not_a_sale", "Only a sale can be returned.")
    approved_by = None
    if not await can(session, user, "sales.refund"):
        approved_by = await _approve(session, user, register, data.approval_pin, "A return")
    lines = {
        line.id: line
        for line in await session.scalars(select(SaleLine).where(SaleLine.sale_id == original.id))
    }
    rules = await rules_of(session, user.business_id)
    picked: list[tuple[SaleLine, Decimal, bool]] = []
    for item in data.lines:
        line = lines.get(item.line_id)
        if line is None:
            raise AppError(404, "not_found", "That item isn't on this sale.")
        left = line.quantity - line.returned
        if item.quantity > left:
            raise AppError(
                422, "too_many", f"Only {left.normalize()} of {line.product_name} can still come back."
            )
        picked.append((line, item.quantity, item.restock))

    # Give back what was paid for each unit: its price after discounts plus the tax added on it.
    refund_lines = []
    subtotal = discount = tax = ZERO
    for line, qty, restock in picked:
        share = qty / line.quantity
        gross = cents(line.unit_price * qty)
        off = cents(line.discount * share)
        line_tax = cents(line.tax * share)
        subtotal += gross
        discount += off
        tax += line_tax
        refund_lines.append((line, qty, restock, gross - off, off, line_tax))
    total = subtotal - discount + tax
    all_cash = all(p.method == "cash" for p in data.payments)
    due = to_nickel(total) if all_cash and rules.payments.cash_rounding == "nickel" else total
    payments = _take_payments(rules.payments, data.payments, due, refund=True)
    drawer = await _open_drawer(session, register) if any(p.method == "cash" for p in payments) else None

    business = await session.get(Business, user.business_id)
    year = datetime.now(ZoneInfo(business.timezone if business else "America/New_York")).year
    fmt = rules.numbering.refund
    number = await next_number(session, user.business_id, "return", fmt)
    ret = Sale(
        business_id=user.business_id,
        kind="return",
        number=number,
        code=format_code(fmt, number, year),
        branch_id=register.branch_id,
        register_id=register.id,
        drawer_id=drawer.id if drawer else None,
        user_id=user.id,
        customer_id=original.customer_id,
        original_id=original.id,
        subtotal=subtotal,
        discount=discount,
        tax=tax,
        rounding=due - total,
        total=due,
        taxes=[{"name": "Tax", "amount": str(tax)}] if tax else [],
        approved_by_id=approved_by,
        note=data.note,
    )
    session.add(ret)
    await session.flush()
    # Points earned on the sale go back in step with what is returned.
    if original.points_earned > 0 and original.customer_id:
        taken = -(
            await session.scalar(
                select(func.coalesce(func.sum(Sale.points_earned), 0)).where(
                    Sale.original_id == original.id, Sale.kind == "return"
                )
            )
            or 0
        )
        paid = original.subtotal - original.discount
        back = int(original.points_earned * (subtotal - discount) / paid) if paid > 0 else 0
        back = min(back, original.points_earned - taken)
        owner = await session.get(Customer, original.customer_id, with_for_update=True)
        if owner is not None and back > 0:
            back = min(back, max(owner.points, 0))
            add_points(session, owner, -back, "return", sale_id=ret.id, user_id=user.id)
            ret.points_earned = -back
    for i, (line, qty, restock, net, off, line_tax) in enumerate(refund_lines):
        line.returned += qty
        session.add(
            SaleLine(
                sale_id=ret.id,
                variant_id=line.variant_id,
                original_line_id=line.id,
                product_name=line.product_name,
                variant_name=line.variant_name,
                sku=line.sku,
                quantity=qty,
                unit_price=line.unit_price,
                discount=off,
                tax=line_tax,
                total=net,
                cost=line.cost,
                restock=restock,
                sort_order=i,
                modifiers=line.modifiers,
                receipt_name=line.receipt_name,
                is_revenue=line.is_revenue,
            )
        )
        if restock and line.variant_id:
            variant = await session.get(Variant, line.variant_id)
            product = await session.get(Product, variant.product_id) if variant else None
            if product is not None and product.track_stock:
                await change_stock(
                    session,
                    business_id=user.business_id,
                    variant_id=line.variant_id,
                    branch_id=register.branch_id,
                    reason="sale_return",
                    user_id=user.id,
                    change=qty,
                    note=ret.code,
                )
    for p in payments:
        p.sale_id = ret.id
        session.add(p)
    await session.commit()
    return await get_sale(session, user, ret.id)


# ---------- Reading ----------


async def _sale(session: AsyncSession, user: User, sale_id: uuid.UUID) -> Sale:
    sale = await session.get(Sale, sale_id)
    if sale is None or sale.business_id != user.business_id:
        raise AppError(404, "not_found", "Sale not found.")
    if not await can(session, user, "sales.view"):
        mine = sale.user_id == user.id
        if not (mine or await can(session, user, "sales.refund")) or not await works_at(
            session, user, sale.branch_id
        ):
            raise AppError(403, "forbidden", "You can only see your own sales.")
    return sale


def receipt_shop(business: Business | None, branch: Branch, rules: ReceiptSettings) -> ReceiptShop:
    city = ", ".join(filter(None, [branch.city, " ".join(filter(None, [branch.state, branch.postal_code]))]))
    return ReceiptShop(
        name=business.name if business else "",
        location=branch.name,
        address=[a for a in [branch.address, branch.address_line2, city] if a],
        phone=branch.phone or (business.phone if business else None),
        logo=business.logo if business else None,
        header=rules.header,
        footer=rules.footer,
        return_policy=rules.return_policy,
        show_logo=rules.show_logo,
        show_address=rules.show_address,
        show_phone=rules.show_phone,
        show_cashier=rules.show_cashier,
        show_tax_breakdown=rules.show_tax_breakdown,
        show_barcode=rules.show_barcode,
        use_alternate_names=rules.use_alternate_names,
    )


async def get_sale(session: AsyncSession, user: User, sale_id: uuid.UUID) -> SaleOut:
    sale = await _sale(session, user, sale_id)
    branch = await session.get(Branch, sale.branch_id)
    assert branch is not None
    business = await session.get(Business, sale.business_id)
    register = await session.get(Register, sale.register_id) if sale.register_id else None
    customer = await session.get(Customer, sale.customer_id) if sale.customer_id else None
    people = {
        i: n
        for i, n in await session.execute(
            select(User.id, User.name).where(
                User.id.in_({x for x in [sale.user_id, sale.approved_by_id] if x})
            )
        )
    }
    original = await session.get(Sale, sale.original_id) if sale.original_id else None
    returns = list(
        await session.scalars(select(Sale.code).where(Sale.original_id == sale.id).order_by(Sale.number))
    )
    show_cost = await can(session, user, "products.edit") or await can(session, user, "inventory.costs")
    lines = await session.scalars(
        select(SaleLine).where(SaleLine.sale_id == sale.id).order_by(SaleLine.sort_order)
    )
    offers = await session.scalars(
        select(SaleOffer).where(SaleOffer.sale_id == sale.id).order_by(SaleOffer.sort_order)
    )
    payments = await session.scalars(
        select(SalePayment).where(SalePayment.sale_id == sale.id).order_by(SalePayment.created_at)
    )
    rules = await rules_of(session, sale.business_id)
    return SaleOut(
        id=sale.id,
        kind=sale.kind,
        code=sale.code,
        offline_code=sale.offline_code,
        review=sale.review or [] if await can(session, user, "sales.view") else [],
        created_at=_utc(sale.created_at),
        branch_id=sale.branch_id,
        branch_name=branch.name,
        register_name=register.name if register else None,
        cashier=people.get(sale.user_id) if sale.user_id else None,
        customer_id=sale.customer_id,
        customer_name=_person(customer),
        customer_email=customer.email if customer else None,
        original_id=sale.original_id,
        original_code=original.code if original else None,
        returns=returns,
        subtotal=sale.subtotal,
        discount=sale.discount,
        offers=[OfferPart(name=o.name, amount=o.amount) for o in offers],
        tax=sale.tax,
        taxes=[TaxPart(name=t["name"], amount=Decimal(t["amount"])) for t in sale.taxes or []],
        tip=sale.tip,
        rounding=sale.rounding,
        total=sale.total,
        age_check=sale.age_check,
        approved_by=people.get(sale.approved_by_id) if sale.approved_by_id else None,
        note=sale.note,
        points_used=sale.points_used or 0,
        points_earned=sale.points_earned or 0,
        reward=sale.reward or ZERO,
        points_balance=customer.points
        if customer is not None
        and (sale.points_used or sale.points_earned)
        and (await reward_settings(session, sale.business_id)).show_on_receipt
        else None,
        lines=[
            SaleLineOut(
                id=line.id,
                variant_id=line.variant_id,
                product_name=line.product_name,
                variant_name=line.variant_name,
                sku=line.sku,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount=line.discount,
                tax=line.tax,
                total=line.total,
                cost=line.cost if show_cost else None,
                returned=line.returned,
                restock=line.restock,
                modifiers=[LineModifier.model_validate(m) for m in line.modifiers or []],
                receipt_name=line.receipt_name,
            )
            for line in lines
        ],
        payments=[
            PaymentOut(
                method=p.method,
                name=p.name,
                amount=p.amount,
                tendered=p.tendered,
                change=p.change,
                reference=p.reference,
            )
            for p in payments
        ],
        receipt=receipt_shop(business, branch, rules.receipt),
    )


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


async def list_sales(
    session: AsyncSession,
    user: User,
    *,
    branch_id: uuid.UUID | None,
    kind: str | None,
    search: str | None,
    start: date | None,
    end: date | None,
    customer_id: uuid.UUID | None,
    page: int,
    page_size: int,
) -> SalePage:
    from app.modules.registers.service import branch_ids_of

    query: Select[Any] = select(Sale).where(Sale.business_id == user.business_id)
    if not await can(session, user, "sales.view"):
        query = query.where(Sale.user_id == user.id)
    mine = await branch_ids_of(session, user)
    if mine:
        query = query.where(Sale.branch_id.in_(mine))
    if branch_id:
        query = query.where(Sale.branch_id == branch_id)
    if kind in {"sale", "return"}:
        query = query.where(Sale.kind == kind)
    if customer_id:
        query = query.where(Sale.customer_id == customer_id)
    business = await session.get(Business, user.business_id)
    tz = ZoneInfo(business.timezone if business else "America/New_York")
    if start:
        query = query.where(Sale.created_at >= datetime.combine(start, time.min, tz).astimezone(UTC))
    if end:
        query = query.where(
            Sale.created_at < datetime.combine(end + timedelta(days=1), time.min, tz).astimezone(UTC)
        )
    if search and search.strip():
        text = f"%{search.strip().lower()}%"
        matches = select(Customer.id).where(
            Customer.business_id == user.business_id,
            or_(
                func.lower(
                    func.coalesce(Customer.first_name, "") + " " + func.coalesce(Customer.last_name, "")
                ).like(text),
                Customer.phone.like(text),
                func.lower(Customer.email).like(text),
            ),
        )
        query = query.where(
            or_(
                func.lower(Sale.code).like(text),
                func.lower(Sale.offline_code).like(text),
                Sale.customer_id.in_(matches),
            )
        )

    sub = query.subquery()
    total, count_sales, net = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(case((sub.c.kind == "sale", 1), else_=0)), 0),
                func.coalesce(func.sum(case((sub.c.kind == "sale", sub.c.total), else_=-sub.c.total)), 0),
            ).select_from(sub)
        )
    ).one()
    rows = list(
        await session.scalars(
            query.order_by(Sale.created_at.desc(), Sale.number.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    ids = [s.id for s in rows]
    branches = dict(
        (
            await session.execute(
                select(Branch.id, Branch.name).where(Branch.business_id == user.business_id)
            )
        ).all()
    )
    people = dict(
        (
            await session.execute(
                select(User.id, User.name).where(User.id.in_({s.user_id for s in rows if s.user_id}))
            )
        ).all()
    )
    customers = {
        c.id: c
        for c in await session.scalars(
            select(Customer).where(Customer.id.in_({s.customer_id for s in rows if s.customer_id}))
        )
    }
    items = dict(
        (
            await session.execute(
                select(SaleLine.sale_id, func.sum(SaleLine.quantity))
                .where(SaleLine.sale_id.in_(ids))
                .group_by(SaleLine.sale_id)
            )
        ).all()
    )
    methods: dict[uuid.UUID, list[str]] = {}
    for sale_id, name in await session.execute(
        select(SalePayment.sale_id, SalePayment.name).where(SalePayment.sale_id.in_(ids))
    ):
        methods.setdefault(sale_id, [])
        if name not in methods[sale_id]:
            methods[sale_id].append(name)
    returned = set(await session.scalars(select(Sale.original_id).where(Sale.original_id.in_(ids))))
    return SalePage(
        page=page,
        page_size=page_size,
        items=[
            SaleRow(
                id=s.id,
                kind=s.kind,
                code=s.code,
                offline_code=s.offline_code,
                created_at=_utc(s.created_at),
                branch_name=branches.get(s.branch_id, ""),
                cashier=people.get(s.user_id) if s.user_id else None,
                customer_name=_person(customers.get(s.customer_id)) if s.customer_id else None,
                items=Decimal(items.get(s.id) or 0),
                total=s.total,
                methods=methods.get(s.id, []),
                has_returns=s.id in returned,
            )
            for s in rows
        ],
        total=int(total or 0),
        net=cents(Decimal(net or 0)),
        count_sales=int(count_sales or 0),
        count_returns=int(total or 0) - int(count_sales or 0),
    )


# ---------- Drawer and receipts ----------


async def cash_by_drawer(session: AsyncSession, drawer_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """Cash each drawer took in from sales, less cash given back on returns."""
    if not drawer_ids:
        return {}
    rows = await session.execute(
        select(Sale.drawer_id, Sale.kind, func.sum(SalePayment.amount))
        .join(SalePayment, SalePayment.sale_id == Sale.id)
        .where(Sale.drawer_id.in_(drawer_ids), SalePayment.method == "cash")
        .group_by(Sale.drawer_id, Sale.kind)
    )
    found: dict[uuid.UUID, Decimal] = {}
    for drawer_id, kind, amount in rows:
        if drawer_id is None:
            continue
        value = Decimal(amount or 0)
        found[drawer_id] = found.get(drawer_id, ZERO) + (value if kind == "sale" else -value)
    return found


def modifier_words(added: list[LineModifier], alternate: bool = False) -> list[str]:
    """ "Extra coal x2 ($1.00)": the price of one, when it isn't free."""
    return [
        ((m.receipt_name if alternate else None) or m.name)
        + (f" x{m.quantity}" if m.quantity > 1 else "")
        + (f" (${m.price})" if m.price else "")
        for m in added
    ]


def receipt_text(sale: SaleOut) -> str:
    r = sale.receipt
    out = [r.name, r.location, *(r.address if r.show_address else [])]
    if r.show_phone and r.phone:
        out.append(r.phone)
    if r.header:
        out += ["", r.header]
    title = "Return" if sale.kind == "return" else "Receipt"
    out += ["", f"{title} {sale.code}", sale.created_at.strftime("%m/%d/%Y %I:%M %p UTC")]
    if r.show_cashier and sale.cashier:
        out.append(f"Cashier: {sale.cashier}")
    out.append("")
    for line in sale.lines:
        name = " ".join(filter(None, [line.receipt_name or line.product_name, line.variant_name]))
        out.append(f"{line.quantity.normalize():f} x {name}  ${line.total}")
        out += [f"  + {words}" for words in modifier_words(line.modifiers, r.use_alternate_names)]
    out += ["", f"Subtotal  ${sale.subtotal}"]
    out += [f"{o.name}  -${o.amount}" for o in sale.offers]
    other = sale.discount - sum((o.amount for o in sale.offers), ZERO)
    if other > 0:
        out.append(f"Discount  -${other}")
    if r.show_tax_breakdown:
        out += [f"{t.name}  ${t.amount}" for t in sale.taxes]
    elif sale.tax:
        out.append(f"Tax  ${sale.tax}")
    if sale.tip:
        out.append(f"Tip  ${sale.tip}")
    if sale.rounding:
        out.append(f"Rounding  ${sale.rounding}")
    out.append(f"{'Refund' if sale.kind == 'return' else 'Total'}  ${sale.total}")
    for p in sale.payments:
        out.append(f"{p.name}  ${p.amount}")
        if p.change:
            out.append(f"Change  ${p.change}")
    if r.return_policy:
        out += ["", r.return_policy]
    if r.footer:
        out += ["", r.footer]
    return "\n".join(out)


async def email_receipt(session: AsyncSession, user: User, sale_id: uuid.UUID, email: str) -> None:
    from app.core.mailer import send_email

    sale = await get_sale(session, user, sale_id)
    subject = f"Your receipt from {sale.receipt.name} ({sale.code})"
    await send_email(email, subject, receipt_text(sale))
