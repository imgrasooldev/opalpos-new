"""Departments inside a location, and the record of staff moving between locations and departments."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, IdMixin, TimestampMixin


class Department(IdMixin, TimestampMixin, Base):
    """A part of one location with its own staff (e.g. "Vape counter"), optionally with a manager."""

    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("branch_id", "name"),)

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    # Their staff can switch in with a PIN on the manager's device.
    manager_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL", use_alter=True, name="fk_departments_manager_id_users")
    )
    is_active: Mapped[bool] = mapped_column(default=True)


class StaffMove(IdMixin, TimestampMixin, Base):
    """One transfer: from a location/department to another, now or from a date (kept as history)."""

    __tablename__ = "staff_moves"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    from_branch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("branches.id", ondelete="SET NULL"))
    from_department_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL")
    )
    to_branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"))
    to_department_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL")
    )
    effective_on: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(12), default="scheduled")  # scheduled | done | cancelled
    # Keep their access to the old location too (covering shifts), instead of only the new one.
    keep_access: Mapped[bool] = mapped_column(default=False)
    reason: Mapped[str | None] = mapped_column(String(200))
    by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Why a scheduled move is still waiting (e.g. they were clocked in when it was due).
    held_reason: Mapped[str | None] = mapped_column(String(200))


class Job(IdMixin, TimestampMixin, Base):
    """A kind of work with its usual hourly pay (e.g. "Cashier $15", "Shift lead $18"), as on Toast/Square."""

    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("business_id", "name"),)

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    hourly_rate: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    is_active: Mapped[bool] = mapped_column(default=True)


class UserJob(Base):
    """A job a person does, optionally at their own rate instead of the job's."""

    __tablename__ = "user_jobs"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    hourly_rate: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
