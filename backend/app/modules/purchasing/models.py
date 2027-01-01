"""Suppliers: order stock and receive it into a location, send it back, and the credit they owe."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin


class Supplier(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "suppliers"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(150))
    contact_name: Mapped[str | None] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(254))
    address: Mapped[str | None] = mapped_column(String(500))
    account_number: Mapped[str | None] = mapped_column(String(60))  # the shop's account with the supplier
    notes: Mapped[str | None] = mapped_column(String(1000))
    is_active: Mapped[bool] = mapped_column(default=True)


class PurchaseOrder(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """draft -> ordered -> partial (some received) -> received; or cancelled; or closed (rest won't come)."""

    __tablename__ = "purchase_orders"
    __table_args__ = (UniqueConstraint("business_id", "number"),)

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10), default="draft")
    expected_on: Mapped[date | None] = mapped_column(Date)
    reference: Mapped[str | None] = mapped_column(String(60))  # supplier's invoice / order number
    note: Mapped[str | None] = mapped_column(String(500))
    shipping: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    ordered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PurchaseOrderLine(IdMixin, AdminTempMixin, Base):
    __tablename__ = "purchase_order_lines"
    __table_args__ = (UniqueConstraint("order_id", "variant_id"),)

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("purchase_orders.id", ondelete="CASCADE"), index=True
    )
    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("product_variants.id", ondelete="CASCADE"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    received_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal(0))
    # Bought in packs, e.g. "Carton" of 10 at 95.00 each. `quantity` is still in single units, and
    # `unit_cost` is the pack's cost shared over them, to the cent; the total goes by the pack's cost.
    pack_name: Mapped[str | None] = mapped_column(String(40))
    pack_units: Mapped[int | None] = mapped_column()
    pack_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))


class SupplierReturn(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """Stock going back to a supplier: draft -> sent (left the shelf) -> credited; or cancelled."""

    __tablename__ = "supplier_returns"
    __table_args__ = (UniqueConstraint("business_id", "number"),)

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"))
    # The purchase order it came in with, when known.
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("purchase_orders.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(10), default="draft")
    reference: Mapped[str | None] = mapped_column(String(60))  # the supplier's return number (RMA)
    note: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    sent_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SupplierReturnLine(IdMixin, AdminTempMixin, Base):
    __tablename__ = "supplier_return_lines"
    __table_args__ = (UniqueConstraint("return_id", "variant_id"),)

    return_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("supplier_returns.id", ondelete="CASCADE"), index=True
    )
    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("product_variants.id", ondelete="CASCADE"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    reason: Mapped[str] = mapped_column(String(12), default="other")
    # Expiry batches that left with it: [{"expires_on", "lot_code", "quantity"}].
    lots: Mapped[list[dict[str, str | None]] | None] = mapped_column(JSON)


class SupplierCredit(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """One change of what a supplier owes the shop. Their balance is the sum of the amounts."""

    __tablename__ = "supplier_credits"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    # return | added (more credit); used | refunded (less).
    kind: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))  # below zero when it was used or paid out
    return_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("supplier_returns.id", ondelete="CASCADE"), unique=True
    )
    # The purchase order it was used on.
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("purchase_orders.id", ondelete="SET NULL"), index=True
    )
    reference: Mapped[str | None] = mapped_column(String(60))  # credit memo or check number
    note: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
