"""Promo codes, the shop's OpalPOS credit, and refunds.

- A coupon takes a percent or a dollar amount off the plan price on each monthly invoice, for
  `duration_months` invoices (or forever). A shop has at most one running discount.
- Credit is a balance per shop (a ledger of + and - entries). A new invoice uses it first, as a
  payment by "OpalPOS credit".
- A refund gives money back on a payment, either outside OpalPOS (card / bank) or as credit.
"""

import uuid
from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.admin.audit import audit
from app.modules.admin.models import PlatformAdmin
from app.modules.billing.models import (
    Coupon,
    CreditEntry,
    Invoice,
    InvoiceStatus,
    Payment,
    PaymentMethod,
    Refund,
    ShopDiscount,
)
from app.modules.business.models import Business

CODE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{2,29}$"


def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def today() -> date:
    return datetime.now(UTC).date()


# ---- schemas ----


class CouponCreate(BaseModel):
    code: str = Field(pattern=CODE_PATTERN)
    description: str | None = Field(default=None, max_length=200)
    percent_off: int | None = Field(default=None, ge=1, le=100)
    amount_off_cents: int | None = Field(default=None, ge=1, le=10_000_000)
    duration_months: int | None = Field(default=None, ge=1, le=36)
    max_redemptions: int | None = Field(default=None, ge=1, le=100_000)
    redeem_by: date | None = None

    @model_validator(mode="after")
    def one_kind(self) -> CouponCreate:
        if (self.percent_off is None) == (self.amount_off_cents is None):
            raise ValueError("Give a percent off or an amount off (one of them).")
        return self


class CouponUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=200)
    max_redemptions: int | None = Field(default=None, ge=1, le=100_000)
    redeem_by: date | None = None
    is_active: bool | None = None


class CouponOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    description: str | None
    percent_off: int | None
    amount_off_cents: int | None
    duration_months: int | None
    max_redemptions: int | None
    times_redeemed: int
    redeem_by: date | None
    is_active: bool
    created_by: str
    created_at: datetime
    usable: bool = True


class DiscountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    percent_off: int | None
    amount_off_cents: int | None
    months_left: int | None
    applied_by: str
    created_at: datetime


class CreditEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    amount_cents: int
    reason: str
    created_by: str
    created_at: datetime


class ShopBillingExtras(BaseModel):
    """What the admin business page shows: the running discount and the credit balance."""

    discount: DiscountOut | None
    credit_cents: int
    credits: list[CreditEntryOut]


class ShopSavings(BaseModel):
    """What the shop sees: its running promo code and its credit balance."""

    discount: DiscountOut | None
    summary: str | None
    credit_cents: int


class ApplyCode(BaseModel):
    code: str = Field(pattern=CODE_PATTERN)


class CreditCreate(BaseModel):
    """+ adds credit, - takes it away (a correction)."""

    amount_cents: int = Field(ge=-10_000_000, le=10_000_000)
    reason: str = Field(min_length=2, max_length=200)


class RefundCreate(BaseModel):
    amount_cents: int = Field(ge=1, le=10_000_000)
    reason: str = Field(min_length=2, max_length=200)
    to_credit: bool = False  # True: back as OpalPOS credit; False: back to the card / bank


class RefundOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    payment_id: uuid.UUID
    amount_cents: int
    reason: str
    to_credit: bool
    created_by: str
    created_at: datetime


# ---- coupons ----


def describe(percent_off: int | None, amount_off_cents: int | None, months: int | None) -> str:
    off = f"{percent_off}% off" if percent_off is not None else f"{money(amount_off_cents or 0)} off"
    if months is None:
        return f"{off} every month"
    return f"{off} for {months} month{'s' if months != 1 else ''}"


def usable(coupon: Coupon) -> bool:
    if not coupon.is_active:
        return False
    if coupon.redeem_by and coupon.redeem_by < today():
        return False
    return coupon.max_redemptions is None or coupon.times_redeemed < coupon.max_redemptions


def coupon_out(coupon: Coupon) -> CouponOut:
    return CouponOut.model_validate(coupon).model_copy(update={"usable": usable(coupon)})


async def list_coupons(session: AsyncSession) -> list[CouponOut]:
    rows = await session.scalars(select(Coupon).order_by(Coupon.created_at.desc()))
    return [coupon_out(c) for c in rows]


async def create_coupon(session: AsyncSession, admin: PlatformAdmin, data: CouponCreate) -> CouponOut:
    code = data.code.upper()
    if await session.scalar(select(Coupon.id).where(Coupon.code == code)):
        raise AppError(409, "code_taken", "A coupon with this code already exists.")
    coupon = Coupon(
        code=code,
        description=(data.description or "").strip() or None,
        percent_off=data.percent_off,
        amount_off_cents=data.amount_off_cents,
        duration_months=data.duration_months,
        max_redemptions=data.max_redemptions,
        redeem_by=data.redeem_by,
        created_by=admin.name,
    )
    session.add(coupon)
    audit(
        session,
        admin,
        "created_coupon",
        f"{code}: {describe(data.percent_off, data.amount_off_cents, data.duration_months)}",
    )
    await session.commit()
    return coupon_out(coupon)


async def update_coupon(
    session: AsyncSession, admin: PlatformAdmin, coupon_id: uuid.UUID, data: CouponUpdate
) -> CouponOut:
    coupon = await session.get(Coupon, coupon_id)
    if coupon is None:
        raise AppError(404, "not_found", "Coupon not found.")
    for field in data.model_fields_set:
        setattr(coupon, field, getattr(data, field))
    audit(session, admin, "updated_coupon", coupon.code)
    await session.commit()
    return coupon_out(coupon)


# ---- one shop ----


async def running_discount(session: AsyncSession, business_id: uuid.UUID) -> ShopDiscount | None:
    return await session.scalar(
        select(ShopDiscount).where(ShopDiscount.business_id == business_id, ShopDiscount.ended_at.is_(None))
    )


async def credit_balance(session: AsyncSession, business_id: uuid.UUID) -> int:
    total = await session.scalar(
        select(func.coalesce(func.sum(CreditEntry.amount_cents), 0)).where(
            CreditEntry.business_id == business_id
        )
    )
    return int(total or 0)


async def extras(session: AsyncSession, business_id: uuid.UUID) -> ShopBillingExtras:
    discount = await running_discount(session, business_id)
    credits = await session.scalars(
        select(CreditEntry)
        .where(CreditEntry.business_id == business_id)
        .order_by(CreditEntry.created_at.desc())
        .limit(50)
    )
    return ShopBillingExtras(
        discount=DiscountOut.model_validate(discount) if discount else None,
        credit_cents=await credit_balance(session, business_id),
        credits=[CreditEntryOut.model_validate(c) for c in credits],
    )


async def shop_savings(session: AsyncSession, business_id: uuid.UUID) -> ShopSavings:
    discount = await running_discount(session, business_id)
    return ShopSavings(
        discount=DiscountOut.model_validate(discount) if discount else None,
        summary=describe(discount.percent_off, discount.amount_off_cents, discount.months_left)
        if discount
        else None,
        credit_cents=await credit_balance(session, business_id),
    )


async def apply_code(session: AsyncSession, business: Business, code: str, applied_by: str) -> ShopDiscount:
    """Put a coupon on the shop (replacing a running one). The caller audits and commits."""
    coupon = await session.scalar(select(Coupon).where(Coupon.code == code.upper()).with_for_update())
    if coupon is None or not usable(coupon):
        raise AppError(422, "bad_code", "This promo code isn't valid or has expired.")
    running = await running_discount(session, business.id)
    if running is not None:
        if running.coupon_id == coupon.id:
            raise AppError(409, "already_applied", "This promo code is already on the account.")
        running.ended_at = datetime.now(UTC)
    coupon.times_redeemed += 1
    discount = ShopDiscount(
        business_id=business.id,
        coupon_id=coupon.id,
        code=coupon.code,
        percent_off=coupon.percent_off,
        amount_off_cents=coupon.amount_off_cents,
        months_left=coupon.duration_months,
        applied_by=applied_by,
    )
    session.add(discount)
    await session.flush()
    return discount


async def admin_apply_code(
    session: AsyncSession, admin: PlatformAdmin, business: Business, code: str
) -> ShopBillingExtras:
    discount = await apply_code(session, business, code, admin.name)
    audit(
        session,
        admin,
        "applied_coupon",
        f"{discount.code}: {describe(discount.percent_off, discount.amount_off_cents, discount.months_left)}",
        business,
    )
    await session.commit()
    return await extras(session, business.id)


async def end_discount(session: AsyncSession, admin: PlatformAdmin, business: Business) -> ShopBillingExtras:
    running = await running_discount(session, business.id)
    if running is not None:
        running.ended_at = datetime.now(UTC)
        audit(session, admin, "removed_coupon", running.code, business)
        await session.commit()
    return await extras(session, business.id)


async def add_credit(
    session: AsyncSession, admin: PlatformAdmin, business: Business, data: CreditCreate
) -> ShopBillingExtras:
    if data.amount_cents == 0:
        raise AppError(422, "zero", "Enter an amount other than zero.")
    if data.amount_cents < 0 and await credit_balance(session, business.id) + data.amount_cents < 0:
        raise AppError(422, "too_much", "That is more than the shop's credit.")
    session.add(
        CreditEntry(
            business_id=business.id,
            amount_cents=data.amount_cents,
            reason=data.reason.strip(),
            created_by=admin.name,
        )
    )
    verb = "Added" if data.amount_cents > 0 else "Removed"
    audit(
        session, admin, "changed_credit", f"{verb} {money(abs(data.amount_cents))}: {data.reason}", business
    )
    await session.commit()
    return await extras(session, business.id)


# ---- used when an invoice is made ----


async def discount_for(
    session: AsyncSession, business_id: uuid.UUID, price_cents: int
) -> tuple[int, str | None]:
    """The discount on this month's plan price, and the code. Counts one month off the discount."""
    running = await running_discount(session, business_id)
    if running is None or price_cents <= 0:
        return 0, None
    if running.percent_off is not None:
        off = round(price_cents * running.percent_off / 100)
    else:
        off = min(price_cents, running.amount_off_cents or 0)
    if running.months_left is not None:
        running.months_left -= 1
        if running.months_left <= 0:
            running.ended_at = datetime.now(UTC)
    return off, running.code


async def use_credit(session: AsyncSession, invoice: Invoice, by: str) -> int:
    """Pay what the shop's credit covers on a new invoice. Returns the cents used. The caller commits."""
    if invoice.business_id is None:
        return 0
    owed = invoice.amount_cents - invoice.paid_cents
    available = await credit_balance(session, invoice.business_id)
    used = min(owed, available)
    if used <= 0:
        return 0
    session.add(
        CreditEntry(
            business_id=invoice.business_id,
            amount_cents=-used,
            reason=f"Used on {invoice.number}",
            invoice_id=invoice.id,
            created_by=by,
        )
    )
    session.add(
        Payment(
            business_id=invoice.business_id,
            business_name=invoice.business_name,
            invoice_id=invoice.id,
            amount_cents=used,
            method=PaymentMethod.Credit,
            reference=None,
            received_on=today(),
            notes="From the shop's OpalPOS credit",
            recorded_by=by,
        )
    )
    invoice.paid_cents += used
    if invoice.paid_cents >= invoice.amount_cents:
        invoice.status = InvoiceStatus.Paid
        invoice.paid_at = datetime.now(UTC)
    return used


# ---- refunds ----


async def refund_payment(
    session: AsyncSession, admin: PlatformAdmin, payment_id: uuid.UUID, data: RefundCreate
) -> RefundOut:
    payment = await session.get(Payment, payment_id, with_for_update=True)
    if payment is None:
        raise AppError(404, "not_found", "Payment not found.")
    if payment.method == PaymentMethod.Credit and not data.to_credit:
        raise AppError(422, "credit_payment", "This was paid with credit. Refund it as credit.")
    left = payment.amount_cents - payment.refunded_cents
    if data.amount_cents > left:
        raise AppError(422, "too_much", f"Only {money(left)} of this payment can be refunded.")
    payment.refunded_cents += data.amount_cents
    refund = Refund(
        payment_id=payment.id,
        business_id=payment.business_id,
        business_name=payment.business_name,
        amount_cents=data.amount_cents,
        reason=data.reason.strip(),
        to_credit=data.to_credit,
        created_by=admin.name,
    )
    session.add(refund)
    if data.to_credit and payment.business_id is not None:
        session.add(
            CreditEntry(
                business_id=payment.business_id,
                amount_cents=data.amount_cents,
                reason=f"Refund: {data.reason.strip()}",
                created_by=admin.name,
            )
        )
    business = await session.get(Business, payment.business_id) if payment.business_id else None
    where = "as OpalPOS credit" if data.to_credit else "to the card / bank"
    audit(session, admin, "refunded_payment", f"{money(data.amount_cents)} {where}: {data.reason}", business)
    await session.flush()
    out = RefundOut.model_validate(refund)
    await session.commit()
    return out


async def list_refunds(session: AsyncSession, payment_id: uuid.UUID) -> list[RefundOut]:
    rows = await session.scalars(
        select(Refund).where(Refund.payment_id == payment_id).order_by(Refund.created_at)
    )
    return [RefundOut.model_validate(r) for r in rows]
