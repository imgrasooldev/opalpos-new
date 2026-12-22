"""A business (tenant) and its branches. Every business-owned row carries business_id."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, SmallInteger, String, Text, false, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin


class Business(IdMixin, TimestampMixin, Base):
    __tablename__ = "businesses"

    name: Mapped[str] = mapped_column(String(150))
    # Web address of the shop: <slug>.<store domain>. Made from the name at sign-up.
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(255))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    timezone: Mapped[str] = mapped_column(String(64), default="America/New_York")
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    # When a super admin let the shop in. Empty = pending: only SaaS admins can open it (to set it up).
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Business profile (Settings > Business). Printed on receipts and invoices.
    legal_name: Mapped[str | None] = mapped_column(String(150))
    website: Mapped[str | None] = mapped_column(String(255))
    tax_id: Mapped[str | None] = mapped_column(String(20))  # EIN
    address_line1: Mapped[str | None] = mapped_column(String(200))
    address_line2: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(2))
    postal_code: Mapped[str | None] = mapped_column(String(10))
    country: Mapped[str] = mapped_column(String(2), default="US", server_default="US")
    # Small image as a data: URL (PNG / JPEG / WebP), so receipts can print it without file storage.
    logo: Mapped[str | None] = mapped_column(Text)
    date_format: Mapped[str] = mapped_column(String(10), default="MM/DD/YYYY", server_default="MM/DD/YYYY")
    time_format: Mapped[str] = mapped_column(String(3), default="12h", server_default="12h")
    fiscal_year_start: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")
    week_start: Mapped[str] = mapped_column(String(6), default="sunday", server_default="sunday")
    # Customers can join the shop's customer list from a QR code at the counter (/join/<slug>).
    customer_signup: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Stock alerts: batches expiring within this many days are flagged; a morning summary by email too.
    expiry_warn_days: Mapped[int] = mapped_column(SmallInteger, default=30, server_default="30")
    stock_alert_email: Mapped[bool] = mapped_column(default=True, server_default=true())

    # Subscription. New sign-ups start "trialing" (see app.modules.billing.service.start_trial).
    # Businesses from before plans existed are "active" with no plan, which means no limits.
    plan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plans.id", ondelete="SET NULL"), index=True)
    subscription_status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Closing shop: everything is deleted after this time (SaaS admin can cancel before then).
    delete_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    branches: Mapped[list[Branch]] = relationship(back_populates="business")


class Branch(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "branches"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(150))
    address: Mapped[str | None] = mapped_column(String(500))  # street address
    address_line2: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(2))
    postal_code: Mapped[str | None] = mapped_column(String(10))
    phone: Mapped[str | None] = mapped_column(String(30))
    # Opening hours: [{"day": 0-6 (Sunday first), "open": "09:00", "close": "21:00", "closed": false}]
    hours: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    # Prices here come from this price list (e.g. a shop in a pricier area); items not on it sell at their price.
    price_list_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("price_lists.id", ondelete="SET NULL"))
    is_active: Mapped[bool] = mapped_column(default=True)
    # When OpalPOS sent this location its devices (admin > business > Stores & registers).
    devices_shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    business: Mapped[Business] = relationship(back_populates="branches")
