"""Platform-wide settings and feature flags, managed from the SaaS admin."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, IdMixin, TimestampMixin, utcnow


class PlatformSetting(Base):
    """One setting (key -> JSON value). Missing keys fall back to the defaults in app.core.config."""

    __tablename__ = "platform_settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    updated_by: Mapped[str | None] = mapped_column(String(150))


class FeatureFlag(IdMixin, TimestampMixin, Base):
    """A feature that can be on for every shop, no shop, or only selected shops."""

    __tablename__ = "feature_flags"

    key: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(String(255))
    rollout: Mapped[str] = mapped_column(String(10), default="nobody")  # everyone, nobody, selected


class FeatureFlagShop(Base):
    """A shop that has a "selected" flag turned on."""

    __tablename__ = "feature_flag_shops"

    flag_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("feature_flags.id", ondelete="CASCADE"), primary_key=True
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), primary_key=True, index=True
    )
