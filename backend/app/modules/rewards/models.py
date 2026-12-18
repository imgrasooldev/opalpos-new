"""Reward points history: every point a customer earned, spent, lost to a return or got by hand."""

import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin


class RewardEntry(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "reward_entries"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    sale_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sales.id", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # earn | spend | return | adjust
    points: Mapped[int] = mapped_column()  # + added, - taken off
    balance: Mapped[int] = mapped_column()  # the customer's points after this
    note: Mapped[str | None] = mapped_column(String(200))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
