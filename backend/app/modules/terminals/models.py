"""Card machines (payment terminals) and the card payments sent to them.

Semi-integrated, like Square Terminal / Clover / Dejavoo SPIn: the register sends an amount to the
machine, the customer taps or dips there, and only the result comes back (approved or declined,
card brand, last 4, auth code). Card numbers never reach OpalPOS.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin

MONEY = Numeric(12, 2)


class CardTerminal(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "card_terminals"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    # The register it sits next to (one machine per register).
    register_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("registers.id", ondelete="SET NULL"), unique=True
    )
    name: Mapped[str] = mapped_column(String(60))
    # simulator (for trying things out) | valor (Valor PayTech / PAX, through Valor Connect)
    provider: Mapped[str] = mapped_column(String(20))
    # Per provider, nothing secret: Valor = {"channel_id", "epi"}.
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(default=True)


class CardPayment(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """One amount sent to a card machine, and what came back."""

    __tablename__ = "card_payments"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    terminal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("card_terminals.id", ondelete="SET NULL"), index=True
    )
    register_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("registers.id", ondelete="SET NULL"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    provider: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(MONEY)
    # waiting -> approved | declined | failed | cancelled; approved -> voided (taken back)
    status: Mapped[str] = mapped_column(String(12), default="waiting", index=True)
    message: Mapped[str | None] = mapped_column(String(200))
    card_brand: Mapped[str | None] = mapped_column(String(20))
    last4: Mapped[str | None] = mapped_column(String(4))
    auth_code: Mapped[str | None] = mapped_column(String(20))
    # The machine's / processor's id for this payment (needed to void or refund it later).
    reference: Mapped[str | None] = mapped_column(String(80))
    # The sale it paid for, once the sale is saved (a payment is used once).
    sale_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sales.id", ondelete="SET NULL"), index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What the provider sent back, for support.
    raw: Mapped[dict[str, Any] | None] = mapped_column(JSON)
