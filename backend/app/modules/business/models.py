"""A business (tenant) and its branches. Every business-owned row carries business_id."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, true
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
    address: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(default=True)

    business: Mapped[Business] = relationship(back_populates="branches")
