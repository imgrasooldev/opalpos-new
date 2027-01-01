"""Customers (the shop's customer directory, like Square's) and customer groups."""

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin

# Where a customer came from.
SOURCES = ("manual", "checkout", "id_scan", "signup", "import")


class CustomerGroup(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """E.g. "VIP", "Wholesale buyers", "Vape club"."""

    __tablename__ = "customer_groups"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    # Prices for everyone in the group. A customer's own price list comes first.
    price_list_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("price_lists.id", ondelete="SET NULL"))


class Customer(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (
        # Phone is digits only ("2125550123", or "+44..." for foreign numbers); email is lower case.
        UniqueConstraint("business_id", "phone", name="uq_customers_phone"),
        UniqueConstraint("business_id", "email", name="uq_customers_email"),
        Index("ix_customers_business_name", "business_id", "first_name", "last_name"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    # A quick add at checkout may only have a phone number.
    first_name: Mapped[str | None] = mapped_column(String(80))
    last_name: Mapped[str | None] = mapped_column(String(80))
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(255))
    birthday: Mapped[date | None] = mapped_column(Date)
    company: Mapped[str | None] = mapped_column(String(150))
    address: Mapped[str | None] = mapped_column(String(200))
    address_line2: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(2))
    postal_code: Mapped[str | None] = mapped_column(String(10))
    note: Mapped[str | None] = mapped_column(Text)
    # Prices for this customer at checkout (e.g. Wholesale). Comes before the location's price list.
    price_list_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("price_lists.id", ondelete="SET NULL"))
    # Resale / tax-exempt certificate on file.
    tax_exempt: Mapped[bool] = mapped_column(default=False, server_default=false())
    tax_exempt_id: Mapped[str | None] = mapped_column(String(50))
    # Marketing consent, kept separately with when it last changed (SMS needs written consent in the US).
    email_marketing: Mapped[bool] = mapped_column(default=False, server_default=false())
    sms_marketing: Mapped[bool] = mapped_column(default=False, server_default=false())
    marketing_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(20), default="manual", server_default="manual")
    # Last time staff checked a photo ID (21+). The ID number itself is never kept.
    id_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Reward points to spend (the history is in reward_entries).
    points: Mapped[int] = mapped_column(default=0, server_default="0")


class CustomerGroupMember(Base):
    __tablename__ = "customer_group_members"

    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), primary_key=True
    )
    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customer_groups.id", ondelete="CASCADE"), primary_key=True, index=True
    )
