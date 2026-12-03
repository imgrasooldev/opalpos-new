"""A business (tenant) and its branches. Every business-owned row carries business_id."""

import uuid

from sqlalchemy import ForeignKey, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin


class Business(IdMixin, TimestampMixin, Base):
    __tablename__ = "businesses"

    name: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(255))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    timezone: Mapped[str] = mapped_column(String(64), default="America/New_York")
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())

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
