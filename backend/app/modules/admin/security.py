"""Admin security: signed-in browsers (sessions), allowed addresses, and the new-device email.

- Each admin login makes an AdminSession; the token carries its id. Signing a session out
  ends that browser on its next request.
- Allowed addresses (super admins set them): when the list is not empty, the admin panel only
  works from those IP addresses or ranges (e.g. the office). Shops are not affected.
- The first login from a device + address an admin never used before sends them an email.
"""

import ipaddress
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.throttle import client_ip
from app.modules.admin.audit import audit
from app.modules.admin.models import AdminSession, PlatformAdmin
from app.modules.auth.logins import LoginOut, device_of, user_agent_of
from app.modules.auth.models import LoginEvent
from app.modules.platform.models import PlatformSetting

ALLOWED_KEY = "admin_allowed_ips"
SEEN_EVERY = timedelta(minutes=5)


def now() -> datetime:
    return datetime.now(UTC)


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


# ---- sessions ----


async def start_session(session: AsyncSession, admin: PlatformAdmin, request: Request | None) -> AdminSession:
    stamp = now()
    row = AdminSession(
        admin_id=admin.id,
        ip=(client_ip(request) if request else "unknown")[:64],
        device=device_of(user_agent_of(request) if request else None),
        created_at=stamp,
        last_seen_at=stamp,
        expires_at=stamp + timedelta(minutes=get_settings().admin_token_minutes),
    )
    session.add(row)
    await session.flush()
    return row


async def check_session(session: AsyncSession, admin_id: uuid.UUID, session_id: str) -> AdminSession:
    """The token's session must still be open. Notes when it was last used (every 5 minutes)."""
    try:
        sid = uuid.UUID(session_id)
    except ValueError as exc:
        raise AppError(401, "invalid_token", "Please log in.") from exc
    row = await session.get(AdminSession, sid)
    if row is None or row.admin_id != admin_id or row.revoked_at is not None:
        raise AppError(401, "session_ended", "You were signed out. Please log in again.")
    if now() - _utc(row.last_seen_at) > SEEN_EVERY:
        row.last_seen_at = now()
        await session.commit()
    return row


async def renew_session(session: AsyncSession, session_id: uuid.UUID | None) -> int:
    """The admin is working: keep this browser signed in for another admin_token_minutes, but not past
    admin_session_hours after the log-in. Returns how many minutes the new token works."""
    settings = get_settings()
    row = await session.get(AdminSession, session_id) if session_id else None
    stamp = now()
    minutes = 0
    if row is not None:
        last = _utc(row.created_at) + timedelta(hours=settings.admin_session_hours)
        minutes = min(settings.admin_token_minutes, int((last - stamp).total_seconds() // 60))
    if row is None or minutes < 1:
        raise AppError(401, "session_ended", "Please log in again.")
    row.last_seen_at = stamp
    row.expires_at = stamp + timedelta(minutes=minutes)
    await session.commit()
    return minutes


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    admin_id: uuid.UUID
    admin_name: str | None = None
    ip: str
    device: str
    created_at: datetime
    last_seen_at: datetime
    current: bool = False


async def open_sessions(
    session: AsyncSession, admin_id: uuid.UUID | None = None, current: uuid.UUID | None = None
) -> list[SessionOut]:
    query = (
        select(AdminSession, PlatformAdmin.name)
        .join(PlatformAdmin, PlatformAdmin.id == AdminSession.admin_id)
        .where(AdminSession.revoked_at.is_(None), AdminSession.expires_at > now())
        .order_by(AdminSession.last_seen_at.desc())
    )
    if admin_id:
        query = query.where(AdminSession.admin_id == admin_id)
    rows = (await session.execute(query)).all()
    return [
        SessionOut.model_validate(row).model_copy(update={"admin_name": name, "current": row.id == current})
        for row, name in rows
    ]


async def end_session(
    session: AsyncSession,
    me: PlatformAdmin,
    session_id: uuid.UUID,
    *,
    any_admin: bool = False,
    quiet: bool = False,
) -> None:
    row = await session.get(AdminSession, session_id)
    if row is None or (row.admin_id != me.id and not any_admin):
        raise AppError(404, "not_found", "Session not found.")
    if row.revoked_at is None:
        row.revoked_at = now()
        owner = await session.get(PlatformAdmin, row.admin_id)
        whose = "own" if row.admin_id == me.id else f"{owner.name if owner else 'an admin'}'s"
        if not quiet:
            audit(session, me, "ended_session", f"Signed out {whose} {row.device} ({row.ip})")
        await session.commit()


async def end_all_sessions(session: AsyncSession, admin_id: uuid.UUID) -> None:
    """Password changed or reset, admin removed: every browser of this admin is signed out."""
    await session.execute(
        update(AdminSession)
        .where(AdminSession.admin_id == admin_id, AdminSession.revoked_at.is_(None))
        .values(revoked_at=now())
    )


async def end_other_sessions(session: AsyncSession, me: PlatformAdmin, keep: uuid.UUID | None) -> int:
    query = (
        update(AdminSession)
        .where(AdminSession.admin_id == me.id, AdminSession.revoked_at.is_(None))
        .values(revoked_at=now())
    )
    if keep is not None:
        query = query.where(AdminSession.id != keep)
    result = await session.execute(query)
    count = int(getattr(result, "rowcount", 0) or 0)
    audit(session, me, "ended_session", f"Signed out {count} other browser{'s' if count != 1 else ''}")
    await session.commit()
    return count


# ---- allowed addresses ----

Network = ipaddress.IPv4Network | ipaddress.IPv6Network


def parse_networks(values: list[str]) -> list[Network]:
    return [ipaddress.ip_network(value.strip(), strict=False) for value in values if value.strip()]


async def allowed_addresses(session: AsyncSession) -> list[str]:
    row = await session.get(PlatformSetting, ALLOWED_KEY)
    return list(row.value or []) if row else []


def address_allowed(ip: str, networks: list[Network]) -> bool:
    if not networks:
        return True
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(address in network for network in networks)


async def check_address(session: AsyncSession, request: Request) -> None:
    allowed = await allowed_addresses(session)
    if allowed and not address_allowed(client_ip(request), parse_networks(allowed)):
        raise AppError(
            403, "not_allowed_ip", "The admin panel can't be used from this address. Ask a super admin."
        )


class AllowedIps(BaseModel):
    addresses: list[str] = Field(default_factory=list, max_length=50)
    your_address: str | None = None

    @field_validator("addresses")
    @classmethod
    def valid(cls, values: list[str]) -> list[str]:
        cleaned = []
        for value in values:
            text = value.strip()
            if not text:
                continue
            try:
                ipaddress.ip_network(text, strict=False)
            except ValueError as exc:
                raise ValueError(
                    f"{text} is not an IP address or range (like 203.0.113.7 or 203.0.113.0/24)."
                ) from exc
            cleaned.append(text)
        return cleaned


async def get_allowed(session: AsyncSession, request: Request) -> AllowedIps:
    return AllowedIps(addresses=await allowed_addresses(session), your_address=client_ip(request))


async def set_allowed(
    session: AsyncSession, admin: PlatformAdmin, request: Request, data: AllowedIps
) -> AllowedIps:
    ip = client_ip(request)
    if data.addresses and not address_allowed(ip, parse_networks(data.addresses)):
        raise AppError(
            422,
            "would_lock_out",
            f"Your own address ({ip}) is not in the list, so you would be locked out. Add it first.",
        )
    row = await session.get(PlatformSetting, ALLOWED_KEY)
    if row is None:
        row = PlatformSetting(key=ALLOWED_KEY, value=data.addresses)
        session.add(row)
    else:
        row.value = data.addresses
    row.updated_by = admin.name
    audit(
        session,
        admin,
        "changed_allowed_ips",
        ", ".join(data.addresses) if data.addresses else "Any address (no limit)",
    )
    await session.commit()
    return AllowedIps(addresses=data.addresses, your_address=ip)


# ---- login history of admins ----


async def admin_logins(session: AsyncSession, admin_id: uuid.UUID | None, limit: int = 50) -> list[LoginOut]:
    query = select(LoginEvent, PlatformAdmin.name).outerjoin(
        PlatformAdmin, PlatformAdmin.id == LoginEvent.admin_id
    )
    if admin_id:
        query = query.where(LoginEvent.admin_id == admin_id)
    else:
        query = query.where(LoginEvent.admin_id.is_not(None))
    rows = (await session.execute(query.order_by(LoginEvent.created_at.desc()).limit(limit))).all()
    from app.modules.auth.logins import REASONS

    return [
        LoginOut.model_validate(event).model_copy(
            update={"user_name": name, "reason_text": REASONS.get(event.reason or "", event.reason)}
        )
        for event, name in rows
    ]


async def new_device_email(session: AsyncSession, admin: PlatformAdmin, event: LoginEvent) -> tuple[str, str]:
    from app.modules.notifications.templates import render

    return await render(
        session,
        "new_device",
        {
            "admin_name": admin.name,
            "device": event.device,
            "ip": event.ip,
            "when": f"{_utc(event.created_at):%B %d, %Y at %H:%M} UTC",
            "account_url": f"{get_settings().app_url}/admin/account",
        },
    )
