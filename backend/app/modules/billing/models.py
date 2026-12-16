"""Plans a shop can be on. A business points at one plan and has a subscription status."""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, IdMixin, TimestampMixin, utcnow


class SubscriptionStatus(enum.StrEnum):
    Trialing = "trialing"  # free trial, until trial_ends_at
    Active = "active"  # paying (or set active by an admin)
    PastDue = "past_due"  # payment failed; still works, shows a warning
    Expired = "expired"  # trial ended without a plan: shop is blocked
    Canceled = "canceled"  # stopped by the shop or an admin: shop is blocked
    Unpaid = "unpaid"  # a bill was overdue too long (see platform settings): blocked until paid


BLOCKED_STATUSES = {SubscriptionStatus.Expired, SubscriptionStatus.Canceled, SubscriptionStatus.Unpaid}


class Plan(IdMixin, TimestampMixin, Base):
    __tablename__ = "plans"

    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    description: Mapped[str | None] = mapped_column(String(255))
    price_monthly_cents: Mapped[int] = mapped_column(default=0)
    # None = no limit.
    max_branches: Mapped[int | None] = mapped_column()
    max_users: Mapped[int | None] = mapped_column()
    max_products: Mapped[int | None] = mapped_column()
    is_public: Mapped[bool] = mapped_column(default=True)  # shown to shops on the plans page
    is_active: Mapped[bool] = mapped_column(default=True)  # inactive: no new shops, current ones keep it
    sort_order: Mapped[int] = mapped_column(default=0)


class SubscriptionEvent(IdMixin, Base):
    """One change to a shop's subscription, with its monthly revenue before and after. Reports replay these.

    Platform data, not shop data: no AdminTempMixin, and no foreign key so the history outlives a deleted shop.
    """

    __tablename__ = "subscription_events"

    business_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    business_name: Mapped[str] = mapped_column(String(150))
    # trial_started, trial_ended, new, converted, upgraded, downgraded, churned, reactivated, deleted, changed
    kind: Mapped[str] = mapped_column(String(20))
    status: Mapped[str | None] = mapped_column(String(20))
    plan_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    mrr_before_cents: Mapped[int] = mapped_column(default=0)
    mrr_after_cents: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class InvoiceStatus(enum.StrEnum):
    Open = "open"  # waiting for payment (overdue once due_on has passed)
    Paid = "paid"
    Void = "void"  # cancelled by an admin, nothing owed


class PaymentMethod(enum.StrEnum):
    Card = "card"
    Ach = "ach"
    Check = "check"
    Cash = "cash"
    Credit = "credit"  # taken from the shop's OpalPOS credit balance
    Other = "other"


class Invoice(IdMixin, TimestampMixin, Base):
    """A bill for one shop, made by an admin (manual billing). Platform data: no AdminTempMixin."""

    __tablename__ = "invoices"

    number: Mapped[str] = mapped_column(String(20), unique=True)
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("businesses.id", ondelete="SET NULL"), index=True
    )
    business_name: Mapped[str] = mapped_column(String(150))
    plan_name: Mapped[str | None] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(String(255))
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    amount_cents: Mapped[int] = mapped_column()  # after the discount
    discount_cents: Mapped[int] = mapped_column(default=0, server_default="0")
    discount_code: Mapped[str | None] = mapped_column(String(30))
    paid_cents: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(10), default=InvoiceStatus.Open, index=True)
    due_on: Mapped[date] = mapped_column(Date, index=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[str] = mapped_column(String(150))


class Payment(IdMixin, TimestampMixin, Base):
    """Money received from a shop (card, ACH, check, cash), recorded by an admin."""

    __tablename__ = "payments"

    business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("businesses.id", ondelete="SET NULL"), index=True
    )
    business_name: Mapped[str] = mapped_column(String(150))
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("invoices.id", ondelete="SET NULL"), index=True
    )
    amount_cents: Mapped[int] = mapped_column()
    method: Mapped[str] = mapped_column(String(10))
    reference: Mapped[str | None] = mapped_column(String(100))
    received_on: Mapped[date] = mapped_column(Date, index=True)
    notes: Mapped[str | None] = mapped_column(String(500))
    recorded_by: Mapped[str] = mapped_column(String(150))
    refunded_cents: Mapped[int] = mapped_column(default=0, server_default="0")


class Coupon(IdMixin, TimestampMixin, Base):
    """A promo code: a percent or a dollar amount off the plan price, for some months or forever.

    "One month free" is 100% off for 1 month.
    """

    __tablename__ = "coupons"

    code: Mapped[str] = mapped_column(String(30), unique=True)  # upper case
    description: Mapped[str | None] = mapped_column(String(200))
    percent_off: Mapped[int | None] = mapped_column()  # 1..100
    amount_off_cents: Mapped[int | None] = mapped_column()
    duration_months: Mapped[int | None] = mapped_column()  # None = every month, forever
    max_redemptions: Mapped[int | None] = mapped_column()  # None = no limit
    times_redeemed: Mapped[int] = mapped_column(default=0)
    redeem_by: Mapped[date | None] = mapped_column(Date)  # last day it can be used
    is_active: Mapped[bool] = mapped_column(default=True)
    created_by: Mapped[str] = mapped_column(String(150))


class ShopDiscount(IdMixin, TimestampMixin, Base):
    """A coupon on one shop. At most one running (ended_at empty); months_left None = forever."""

    __tablename__ = "shop_discounts"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    coupon_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("coupons.id", ondelete="SET NULL"))
    code: Mapped[str] = mapped_column(String(30))
    percent_off: Mapped[int | None] = mapped_column()
    amount_off_cents: Mapped[int | None] = mapped_column()
    months_left: Mapped[int | None] = mapped_column()
    applied_by: Mapped[str] = mapped_column(String(150))  # admin name, or "Shop owner"
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CreditEntry(IdMixin, Base):
    """The shop's OpalPOS credit: + added (goodwill, refund to credit), - used on an invoice."""

    __tablename__ = "credit_entries"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    amount_cents: Mapped[int] = mapped_column()
    reason: Mapped[str] = mapped_column(String(200))
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"))
    created_by: Mapped[str] = mapped_column(String(150))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Refund(IdMixin, Base):
    """Money given back on a payment: to the card / bank (outside OpalPOS) or as credit."""

    __tablename__ = "refunds"

    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payments.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("businesses.id", ondelete="SET NULL"), index=True
    )
    business_name: Mapped[str] = mapped_column(String(150))
    amount_cents: Mapped[int] = mapped_column()
    reason: Mapped[str] = mapped_column(String(200))
    to_credit: Mapped[bool] = mapped_column(default=False)
    created_by: Mapped[str] = mapped_column(String(150))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
