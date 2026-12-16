"""Monitoring data: server errors, fixes, and when each background job last ran."""

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, IdMixin, utcnow


class ErrorEvent(IdMixin, Base):
    """One unexpected server error (HTTP 500). Same fingerprint = same bug."""

    __tablename__ = "error_events"

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    fingerprint: Mapped[str] = mapped_column(String(16), index=True)
    method: Mapped[str] = mapped_column(String(10))
    route: Mapped[str] = mapped_column(String(255))
    path: Mapped[str] = mapped_column(String(500))
    error_type: Mapped[str] = mapped_column(String(150))
    message: Mapped[str] = mapped_column(String(1000))
    traceback: Mapped[str] = mapped_column(Text)
    # Who hit it, when known. No foreign keys: errors stay even if the shop is deleted.
    business_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    admin_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)


class ErrorFix(Base):
    """An admin marked this error as fixed. It shows again if it happens after fixed_at."""

    __tablename__ = "error_fixes"

    fingerprint: Mapped[str] = mapped_column(String(16), primary_key=True)
    fixed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    fixed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)


class JobRun(Base):
    """Last run of each Celery job, written by the worker."""

    __tablename__ = "job_runs"

    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    last_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_ok: Mapped[bool | None] = mapped_column()
    last_detail: Mapped[str | None] = mapped_column(String(500))
    runs: Mapped[int] = mapped_column(default=0, server_default="0")
    failures: Mapped[int] = mapped_column(default=0, server_default="0")


class EmailLog(IdMixin, Base):
    """Every email the app tried to send. No body: it can hold a password reset code."""

    __tablename__ = "email_logs"

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    to: Mapped[str] = mapped_column(String(255), index=True)
    subject: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(12))  # sent | failed | not_sent (no SMTP settings)
    error: Mapped[str | None] = mapped_column(String(500))


class Alert(IdMixin, Base):
    """Something wrong, found by the alert checks (worker, every 5 minutes). One row per incident.

    public: shown on the status page (with a plain title, no details).
    """

    __tablename__ = "alerts"

    key: Mapped[str] = mapped_column(String(80), index=True)
    level: Mapped[str] = mapped_column(String(10))  # warning | critical
    title: Mapped[str] = mapped_column(String(200))
    detail: Mapped[str | None] = mapped_column(String(1000))
    public_title: Mapped[str | None] = mapped_column(String(200))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class StatusDay(Base):
    """Per component and day: how many checks ran and how many were fine (status page uptime)."""

    __tablename__ = "status_days"

    component: Mapped[str] = mapped_column(String(30), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    checks: Mapped[int] = mapped_column(default=0)
    ok: Mapped[int] = mapped_column(default=0)
    worst: Mapped[str] = mapped_column(String(10), default="ok")  # ok | warn | down
    last_status: Mapped[str] = mapped_column(String(10), default="ok")
    last_detail: Mapped[str | None] = mapped_column(String(300))
    last_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
