"""A shop's settings: tax rates and the receipt / numbering / payments / age check / notifications sections."""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin


class ShopSettings(TimestampMixin, Base):
    """One row per business. Each section is JSON checked by its schema in shop_settings.schemas.

    A missing row or key means the defaults from the schema.
    """

    __tablename__ = "shop_settings"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), primary_key=True
    )
    receipt: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    numbering: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    payments: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    age_check: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    notifications: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Which register actions need a manager's PIN (see app.modules.registers.approval).
    approvals: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # Cash drawer rules: blind count, safe drop reminder.
    drawer: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # Reward points: how many points a dollar earns and what they are worth.
    rewards: Mapped[dict[str, Any] | None] = mapped_column(JSON)


class TaxRate(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """A sales tax (percent of the price) or an excise tax (percent, per item or per ml of e-liquid)."""

    __tablename__ = "tax_rates"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(10), default="sales")  # sales | excise
    rate_type: Mapped[str] = mapped_column(String(10), default="percent")  # percent | per_unit | per_ml
    rate: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    # Price already includes this tax (common outside the US); off = added at checkout.
    included_in_price: Mapped[bool] = mapped_column(default=False)
    # On = every location, also ones added later. Off = only the locations in tax_rate_branches.
    all_locations: Mapped[bool] = mapped_column(default=True)
    is_active: Mapped[bool] = mapped_column(default=True)


class TaxRateBranch(Base):
    __tablename__ = "tax_rate_branches"

    tax_rate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tax_rates.id", ondelete="CASCADE"), primary_key=True
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("branches.id", ondelete="CASCADE"), primary_key=True
    )
