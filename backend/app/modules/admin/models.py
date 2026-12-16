"""Platform (SaaS) admins: our own team. They are not users of any business."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, IdMixin, TimestampMixin


class AdminRole(enum.StrEnum):
    SuperAdmin = "super_admin"  # everything, including the admin team and deleting businesses
    Support = "support"  # look after shops: edit, reset passwords, open as owner
    Billing = "billing"  # plans, trials and subscriptions; view only for shops


class PlatformAdmin(IdMixin, TimestampMixin, Base):
    __tablename__ = "platform_admins"

    name: Mapped[str] = mapped_column(String(150))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default=AdminRole.SuperAdmin, server_default="super_admin")
    is_active: Mapped[bool] = mapped_column(default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Wrong passwords / codes in a row, and the lock that follows too many of them.
    failed_logins: Mapped[int] = mapped_column(default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Bumped on password change, deactivation, 2FA change: every older token stops working.
    token_version: Mapped[int] = mapped_column(default=0, server_default="0")
    # Their own dashboard: card order, sizes and hidden cards (None = the default layout).
    dashboard_layout: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)

    # Two-step login with an authenticator app. The secret is set first, enabled after a good code.
    totp_secret: Mapped[str | None] = mapped_column(String(64))
    totp_enabled: Mapped[bool] = mapped_column(default=False, server_default=false())
    # sha256 hashes of unused one-time recovery codes, one per line.
    recovery_codes: Mapped[str | None] = mapped_column(Text)


class AdminAction(IdMixin, TimestampMixin, Base):
    """Everything a SaaS admin did: to a business (edit, password reset, open as owner...) or to the
    platform (login, team, plans, settings, feature flags, billing). Platform rows have no business."""

    __tablename__ = "admin_actions"

    admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("platform_admins.id", ondelete="SET NULL"), index=True
    )
    admin_name: Mapped[str] = mapped_column(String(150))
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("businesses.id", ondelete="SET NULL"), index=True
    )
    business_name: Mapped[str | None] = mapped_column(String(150))
    action: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str | None] = mapped_column(String(500))


class AdminResetCode(IdMixin, TimestampMixin, Base):
    """6-digit code emailed to a platform admin who forgot their password. Only its hash is stored."""

    __tablename__ = "admin_reset_codes"

    admin_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("platform_admins.id", ondelete="CASCADE"), index=True
    )
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AdminSession(IdMixin, Base):
    """One signed-in browser of a platform admin. The admin token carries its id ("sid").

    Revoking it signs that browser out on its next request.
    """

    __tablename__ = "admin_sessions"

    admin_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("platform_admins.id", ondelete="CASCADE"), index=True
    )
    ip: Mapped[str] = mapped_column(String(64))
    device: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
