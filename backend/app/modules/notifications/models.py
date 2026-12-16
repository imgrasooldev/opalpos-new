"""In-app notifications (the bell) for shop users and SaaS admins, and admin announcements."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, IdMixin, TimestampMixin, utcnow


class Notification(IdMixin, TimestampMixin, Base):
    """One message for one person: a shop user (user_id) or a SaaS admin (admin_id)."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_inbox", "user_id", "read_at"),
        Index("ix_notifications_admin_inbox", "admin_id", "read_at"),
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("platform_admins.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(40))  # trial_ending, announcement, new_shop, server_error...
    level: Mapped[str] = mapped_column(String(10), default="info")  # info | warning
    title: Mapped[str] = mapped_column(String(150))
    body: Mapped[str | None] = mapped_column(String(1000))
    link: Mapped[str | None] = mapped_column(String(255))  # page in the web app, e.g. /settings/plan
    # Same key for the same person = sent once (e.g. one "trial ends soon" per trial end date).
    key: Mapped[str | None] = mapped_column(String(120), index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Announcement(IdMixin, TimestampMixin, Base):
    """A message from the OpalPOS team to shops. Sending makes one Notification per recipient."""

    __tablename__ = "announcements"

    title: Mapped[str] = mapped_column(String(150))
    body: Mapped[str] = mapped_column(String(1000))
    level: Mapped[str] = mapped_column(String(10), default="info")
    audience: Mapped[str] = mapped_column(String(20))  # owners | everyone
    link: Mapped[str | None] = mapped_column(String(255))
    emailed: Mapped[bool] = mapped_column(default=False)
    recipients: Mapped[int] = mapped_column(default=0)
    admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("platform_admins.id", ondelete="SET NULL"))
    admin_name: Mapped[str] = mapped_column(String(150))


class EmailTemplate(Base):
    """An admin's own wording for one email (Admin → Emails → Templates). No row: the built-in text."""

    __tablename__ = "email_templates"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    updated_by: Mapped[str | None] = mapped_column(String(150))


class SmsLog(IdMixin, Base):
    """Every SMS the platform tried to send (alerts, tests)."""

    __tablename__ = "sms_logs"

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    to: Mapped[str] = mapped_column(String(20), index=True)
    body: Mapped[str] = mapped_column(String(320))
    status: Mapped[str] = mapped_column(String(12))  # sent | failed | not_sent (no SMS settings)
    error: Mapped[str | None] = mapped_column(String(500))
