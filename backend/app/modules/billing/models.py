"""Plans a shop can be on. A business points at one plan and has a subscription status."""

import enum

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, IdMixin, TimestampMixin


class SubscriptionStatus(enum.StrEnum):
    Trialing = "trialing"  # free trial, until trial_ends_at
    Active = "active"  # paying (or set active by an admin)
    PastDue = "past_due"  # payment failed; still works, shows a warning
    Expired = "expired"  # trial ended without a plan: shop is blocked
    Canceled = "canceled"  # stopped by the shop or an admin: shop is blocked


BLOCKED_STATUSES = {SubscriptionStatus.Expired, SubscriptionStatus.Canceled}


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
