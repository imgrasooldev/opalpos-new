"""Registers (shop devices), their cash drawers, and staff time clock.

Like Square / Clover: every device is its own register at one location, with its own cash drawer.
People are not tied to a device: anyone allowed at the location switches in with their PIN.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin

MONEY = Numeric(12, 2)


class Register(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "registers"
    __table_args__ = (
        UniqueConstraint("business_id", "name", name="uq_registers_name"),
        Index("uq_registers_offline_no", "business_id", "offline_no", unique=True),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    # One-time code typed on a device to make it this register (sha256; expires).
    pair_code_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    pair_code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The paired device keeps a secret token (in an httpOnly cookie); only its sha256 is stored.
    device_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    device_name: Mapped[str | None] = mapped_column(String(100))
    # The device's own number, sent by the app: "serial" (on its label) or "android_id". Only a record of
    # which device this is, never a proof: anyone can send any number. Stays after an unpair, so a lost
    # device can still be looked up; the next device replaces it.
    device_serial: Mapped[str | None] = mapped_column(String(64), index=True)
    device_serial_kind: Mapped[str | None] = mapped_column(String(20))
    paired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The web app build the device has loaded (git commit), and its browser ("Chrome on Windows").
    app_version: Mapped[str | None] = mapped_column(String(40))
    browser: Mapped[str | None] = mapped_column(String(60))
    # Its own receipt numbers while the internet is down: 2 = "C2-000017" (see app.modules.offline.sync).
    offline_no: Mapped[int | None]
    # Receipt printer that opens the cash drawer: {"kind", "address", "secure"} (schemas.Printer).
    printer: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    is_active: Mapped[bool] = mapped_column(default=True)


class DrawerSession(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """One cash drawer from start (starting cash) to end (counted cash). Shared by everyone on the register."""

    __tablename__ = "drawer_sessions"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    register_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("registers.id", ondelete="CASCADE"), index=True)
    # = register_id while the drawer is open, NULL after: the unique key allows one open drawer per register.
    open_register_id: Mapped[uuid.UUID | None] = mapped_column(unique=True)
    opened_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    opening_cash: Mapped[Decimal] = mapped_column(MONEY)
    closed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Worked out when the drawer ends, so later changes can't move it.
    expected_cash: Mapped[Decimal | None] = mapped_column(MONEY)
    counted_cash: Mapped[Decimal | None] = mapped_column(MONEY)
    # The manager who approved ending it with a cash difference.
    close_approved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    note: Mapped[str | None] = mapped_column(String(500))
    # Ended by the nightly job, not by a person: counted_cash stays empty until someone counts it.
    auto_closed: Mapped[bool] = mapped_column(default=False, server_default=false())


class DrawerEvent(IdMixin, TimestampMixin, Base):
    """Cash in or out of a drawer, or a count of it.

    pay_in / pay_out: cash in or out with a reason. drop: cash moved to the safe (a safe drop).
    count: a count during the day, e.g. when cashiers hand over; amount is what was counted and
    expected what the drawer should have held then (it moves no cash).
    open: opened by hand without a sale; it moves no cash either.
    Cash sales and refunds come with checkout."""

    __tablename__ = "drawer_events"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("drawer_sessions.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))  # pay_in | pay_out | drop | count | open
    # Positive into the drawer, negative out of it; for a count, the cash counted.
    amount: Mapped[Decimal] = mapped_column(MONEY)
    expected: Mapped[Decimal | None] = mapped_column(MONEY)
    note: Mapped[str | None] = mapped_column(String(200))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # The manager who approved it with their PIN, when the shop asks for approval.
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class TimeEntry(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """A shift on the time clock: clock in at a location, clock out (there or anywhere)."""

    __tablename__ = "time_entries"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    register_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("registers.id", ondelete="SET NULL"))
    # The department they worked in on this shift (kept as it was, even after a transfer).
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    # The job worked on this shift and its hourly pay at clock-in (kept, so pay changes don't rewrite it).
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    hourly_rate: Mapped[Decimal | None] = mapped_column(MONEY)
    # = user_id while clocked in, NULL after: one open shift per person.
    open_user_id: Mapped[uuid.UUID | None] = mapped_column(unique=True)
    clock_in: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    clock_out: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(String(200))
    edited_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class UserBranch(Base):
    """Locations a person may work at. None listed = every location (the owner always has all)."""

    __tablename__ = "user_branches"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("branches.id", ondelete="CASCADE"), primary_key=True, index=True
    )
