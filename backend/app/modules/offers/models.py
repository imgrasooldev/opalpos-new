"""Discounts the register gives by itself (Sales > Discounts): "2 for $30", "buy 2 get 1 free",
"10% off e-liquids this week". Square calls them automatic discounts, Lightspeed promotions."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import JSON, Date, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin


class Offer(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "offers"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    # Printed on the receipt.
    name: Mapped[str] = mapped_column(String(60))
    # percent: value % off each | amount: $value off each | bundle: buy_qty for $value |
    # buy_get: buy buy_qty, get get_qty at value % off (100 = free).
    kind: Mapped[str] = mapped_column(String(10))
    value: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    buy_qty: Mapped[int] = mapped_column(Integer, default=1)
    get_qty: Mapped[int] = mapped_column(Integer, default=0)
    # all | categories | products, and which.
    applies_to: Mapped[str] = mapped_column(String(10), default="all")
    target_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    # None = every location, also ones added later.
    branch_ids: Mapped[list[str] | None] = mapped_column(JSON)
    # In the shop's time zone; both days included. None = no limit.
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    # Days of the week, 0 = Monday; empty = every day. Hours "HH:MM"; an end before the start is past midnight.
    days: Mapped[list[int]] = mapped_column(JSON, default=list)
    from_time: Mapped[str | None] = mapped_column(String(5))
    to_time: Mapped[str | None] = mapped_column(String(5))
    is_active: Mapped[bool] = mapped_column(default=True)


class SaleOffer(IdMixin, Base):
    """An offer given on a sale: its name then, and how much it took off."""

    __tablename__ = "sale_offers"

    sale_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sales.id", ondelete="CASCADE"), index=True)
    offer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("offers.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    sort_order: Mapped[int] = mapped_column(default=0)
