"""Users and their refresh tokens."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Numeric, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, IdMixin, TimestampMixin


class Role(enum.StrEnum):
    Owner = "owner"
    Manager = "manager"
    Cashier = "cashier"


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("username"),
        UniqueConstraint("email"),
        UniqueConstraint("phone"),
        UniqueConstraint("business_id", "pin_hash", name="uq_users_business_pin"),
    )

    # Their own dashboard: card order, sizes and hidden cards (None = the default layout).
    dashboard_layout: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    username: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(150))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(30))
    password_hash: Mapped[str] = mapped_column(String(255))
    # HMAC of the 4-digit PIN (see app.modules.team.service.pin_digest), unique within the shop.
    pin_hash: Mapped[str | None] = mapped_column(String(255))
    # owner, or manager / cashier for staff (password login or PIN only, kept in step with role_id).
    role: Mapped[Role] = mapped_column(
        Enum(Role, name="user_role", values_callable=lambda roles: [r.value for r in roles])
    )
    role_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("business_roles.id", ondelete="SET NULL"), index=True
    )
    commission_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    # Where they normally work (their home location and department); changed by a transfer.
    home_branch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("branches.id", ondelete="SET NULL"))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    # Wrong PINs typed on devices this user opened; too many locks the PIN pad for a while.
    pin_failures: Mapped[int] = mapped_column(default=0, server_default="0")
    pin_locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Bumped on a password reset or "sign out everywhere": older access tokens stop working.
    token_version: Mapped[int] = mapped_column(default=0, server_default="0")
    # Two-step login with an authenticator app (app.core.two_step), for password log-ins.
    totp_secret: Mapped[str | None] = mapped_column(String(64))
    totp_enabled: Mapped[bool] = mapped_column(default=False, server_default=false())
    recovery_codes: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RefreshToken(IdMixin, TimestampMixin, Base):
    """Only the sha256 hash of a token is stored. Each refresh replaces the old token (rotation);
    see app.modules.auth.service.refresh for requests that race with the same one."""

    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    device_name: Mapped[str | None] = mapped_column(String(100))
    # Set for a PIN switch: the password user who opened this device.
    via_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Set for a PIN log-in on a register nobody opened with a password: registers.device_token_hash.
    device_hash: Mapped[str | None] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PasswordResetCode(IdMixin, TimestampMixin, Base):
    """6-digit code sent by email. Only its hash is stored; it expires and allows 5 tries."""

    __tablename__ = "password_reset_codes"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuthThrottle(Base):
    """Counts tries per key (an account, a device, an IP address) and locks the key after too many.

    Times are Unix seconds, so SQLite and Postgres compare them the same way.
    """

    __tablename__ = "auth_throttles"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    hits: Mapped[int] = mapped_column(default=0)
    window_start: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[int | None] = mapped_column()


class LoginEvent(IdMixin, Base):
    """One try to log in (shop user or platform admin), good or bad: who, when, from where, on what.

    Kept 180 days (see app.modules.monitoring.jobs). The admin's own logins have admin_id set.
    """

    __tablename__ = "login_events"

    business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("platform_admins.id", ondelete="CASCADE"), index=True
    )
    login: Mapped[str] = mapped_column(String(150))  # what was typed (or "PIN")
    method: Mapped[str] = mapped_column(String(20))  # password, pin, code (2-step)
    success: Mapped[bool] = mapped_column()
    reason: Mapped[str | None] = mapped_column(String(40))  # error code when it failed
    ip: Mapped[str] = mapped_column(String(64))
    device: Mapped[str] = mapped_column(String(80))  # "Chrome on Windows"
    user_agent: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
