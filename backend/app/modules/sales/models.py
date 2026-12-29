"""Sales and returns rung up on a register.

As on Square / Clover / Lightspeed: a sale keeps a copy of each item's name, price, cost and taxes
as they were at the time, so later price changes never rewrite history. A return is its own
document (kind "return", numbered on its own) that points at the sale it came from.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin

MONEY = Numeric(12, 2)
QTY = Numeric(12, 3)


class Sale(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "sales"
    __table_args__ = (
        UniqueConstraint("business_id", "kind", "number"),
        Index("ix_sales_register_offline", "register_id", "offline_code"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(10), default="sale")  # sale | return
    number: Mapped[int] = mapped_column(Integer)
    # The number as printed, e.g. S-00042 (from Settings > Numbering at the time).
    code: Mapped[str] = mapped_column(String(30), index=True)
    # Made while the internet was down: the number on the customer's receipt, when it reached us, and what
    # the owner should look at: [{"code", "message"}]. created_at is when it was sold.
    offline_code: Mapped[str | None] = mapped_column(String(20))
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review: Mapped[list[dict[str, str]] | None] = mapped_column(JSON)
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    register_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("registers.id", ondelete="SET NULL"))
    drawer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("drawer_sessions.id", ondelete="SET NULL"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"), index=True
    )
    # A return: the sale it came from.
    original_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sales.id", ondelete="SET NULL"), index=True
    )
    # Before discounts and tax; discount on the whole cart; tax added on top (included tax is not in it).
    subtotal: Mapped[Decimal] = mapped_column(MONEY)
    discount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    tax: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    tip: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    # Cash rounding to the nickel (+/- a few cents).
    rounding: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    total: Mapped[Decimal] = mapped_column(MONEY)
    # Taxes on the receipt: [{"name", "amount"}].
    taxes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # ID check: "scanned" | "entered" | "known" (customer checked before); None = not needed.
    age_check: Mapped[str | None] = mapped_column(String(10))
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    note: Mapped[str | None] = mapped_column(String(500))
    # Reward points: spent for money off (reward, part of discount) and earned on this sale.
    # On a return: points_earned is what was taken back (negative).
    points_used: Mapped[int] = mapped_column(default=0, server_default="0")
    points_earned: Mapped[int] = mapped_column(default=0, server_default="0")
    reward: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0), server_default="0")


class SaleLine(IdMixin, Base):
    __tablename__ = "sale_lines"

    sale_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sales.id", ondelete="CASCADE"), index=True)
    variant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("product_variants.id", ondelete="SET NULL"), index=True
    )
    # A return line: the sale line it gives back.
    original_line_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sale_lines.id", ondelete="SET NULL")
    )
    product_name: Mapped[str] = mapped_column(String(200))
    variant_name: Mapped[str] = mapped_column(String(200), default="")
    sku: Mapped[str | None] = mapped_column(String(40))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    unit_price: Mapped[Decimal] = mapped_column(MONEY)
    # Everything taken off this line: its own discount plus its share of a cart discount.
    discount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    # Tax added on top for this line (not tax included in the price).
    tax: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    # quantity x price - discount (what the line costs before added tax).
    total: Mapped[Decimal] = mapped_column(MONEY)
    cost: Mapped[Decimal | None] = mapped_column(MONEY)
    # On a sale line: how many came back so far.
    returned: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    # On a return line: put back on the shelf (False = damaged / thrown away).
    restock: Mapped[bool] = mapped_column(default=True)
    sort_order: Mapped[int] = mapped_column(default=0)
    # What was added to it, for one: [{"name", "receipt_name", "price", "quantity"}]. Their price is in unit_price.
    modifiers: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON(none_as_null=True))
    # Printed instead of product_name (the shop uses alternate names on receipts).
    receipt_name: Mapped[str | None] = mapped_column(String(200))
    # Off = sold for someone else: not in the sales figures.
    is_revenue: Mapped[bool] = mapped_column(default=True, server_default=true())


class SalePayment(IdMixin, TimestampMixin, Base):
    __tablename__ = "sale_payments"

    sale_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sales.id", ondelete="CASCADE"), index=True)
    method: Mapped[str] = mapped_column(String(30))  # cash, card, ... (Settings > Payments)
    name: Mapped[str] = mapped_column(String(30))
    # What it paid (on a return: what was given back).
    amount: Mapped[Decimal] = mapped_column(MONEY)
    # Cash: what the customer handed over, and the change.
    tendered: Mapped[Decimal | None] = mapped_column(MONEY)
    change: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    reference: Mapped[str | None] = mapped_column(String(60))


class HeldSale(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """A cart put on hold (Square "saved ticket", Lightspeed "parked sale"): any register at the
    location can pick it up again. Nothing is charged and stock isn't held for it."""

    __tablename__ = "held_sales"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    register_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("registers.id", ondelete="SET NULL"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"))
    # What the cashier calls it, e.g. "Blue jacket" or the customer's name.
    name: Mapped[str | None] = mapped_column(String(60))
    # The cart as sent (lines, customer, discount, tip), to load back on the register.
    cart: Mapped[dict[str, Any]] = mapped_column(JSON)
    # For the list: "Geek Bar · Mango x2, ..." and the total when it was held.
    summary: Mapped[str] = mapped_column(String(300), default="")
    item_count: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
