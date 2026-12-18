"""Add-ons: features a shop pays for on top of its plan (Shopify apps / Square add-ons).

`addons` is the platform's list (name and monthly price set in the SaaS admin). `business_addons`
says which ones a shop has turned on; the monthly invoice adds their prices to the plan's.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, IdMixin, TimestampMixin


class Addon(TimestampMixin, Base):
    __tablename__ = "addons"

    code: Mapped[str] = mapped_column(String(30), primary_key=True)  # rewards | tips | card_machines
    name: Mapped[str] = mapped_column(String(60))
    description: Mapped[str | None] = mapped_column(String(255))
    price_monthly_cents: Mapped[int] = mapped_column(default=0)
    # Off: shops can't turn it on any more; shops that have it keep it.
    is_active: Mapped[bool] = mapped_column(default=True)
    sort_order: Mapped[int] = mapped_column(default=0)


class BusinessAddon(IdMixin, TimestampMixin, Base):
    __tablename__ = "business_addons"
    __table_args__ = (UniqueConstraint("business_id", "code"),)

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    code: Mapped[str] = mapped_column(ForeignKey("addons.code", ondelete="CASCADE"))
    is_on: Mapped[bool] = mapped_column(default=True)
    # Given at no charge by OpalPOS (not added to the invoice).
    free: Mapped[bool] = mapped_column(default=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    changed_by: Mapped[str | None] = mapped_column(String(150))
