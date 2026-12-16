"""Login history: every try to log in, for the shop's owner and for SaaS admins.

Written in its own session, so a failed try is kept even though the request itself fails.
"""

import re
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import database
from app.core.throttle import client_ip
from app.modules.auth.models import LoginEvent, User

KEEP_DAYS = 180

REASONS = {
    "invalid_credentials": "Wrong login or password",
    "locked": "Locked after too many tries",
    "pin_only": "PIN-only account",
    "business_inactive": "Shop suspended",
    "subscription_ended": "Plan ended",
    "wrong_pin": "Wrong PIN",
    "invalid_code": "Wrong 2-step code",
    "not_allowed_ip": "Address not allowed",
}

_BROWSERS = [
    ("Edge", r"Edg/"),
    ("Opera", r"OPR/"),
    ("Samsung Internet", r"SamsungBrowser"),
    ("Chrome", r"Chrome/|CriOS"),
    ("Firefox", r"Firefox/|FxiOS"),
    ("Safari", r"Safari/"),
]
_SYSTEMS = [
    ("iPhone", r"iPhone"),
    ("iPad", r"iPad"),
    ("Android", r"Android"),
    ("Windows", r"Windows"),
    ("Mac", r"Mac OS X|Macintosh"),
    ("ChromeOS", r"CrOS"),
    ("Linux", r"Linux"),
]


def device_of(user_agent: str | None) -> str:
    """ "Chrome on Windows" from a browser's User-Agent; "Unknown device" when it can't tell."""
    text = user_agent or ""
    browser = next((name for name, pattern in _BROWSERS if re.search(pattern, text)), None)
    system = next((name for name, pattern in _SYSTEMS if re.search(pattern, text)), None)
    if browser and system:
        return f"{browser} on {system}"
    return browser or system or "Unknown device"


def user_agent_of(request: Request) -> str | None:
    agent = request.headers.get("user-agent")
    return agent[:300] if agent else None


async def record(
    request: Request,
    *,
    login: str,
    method: str,
    success: bool,
    reason: str | None = None,
    user: User | None = None,
    business_id: uuid.UUID | None = None,
    admin_id: uuid.UUID | None = None,
    admin_email: str | None = None,
) -> LoginEvent:
    """Save one try (in its own session). For an unknown login the shop is found from the name, if any."""
    agent = user_agent_of(request)
    async with database.SessionLocal() as session:
        if admin_email:
            from app.modules.admin.models import PlatformAdmin

            admin_id = await session.scalar(
                select(PlatformAdmin.id).where(PlatformAdmin.email == admin_email.strip().lower())
            )
            if admin_id is None:
                return LoginEvent()  # not an admin: nothing to keep (nobody's history)
        elif user is None and admin_id is None and business_id is None and login:
            from app.modules.auth.service import find_by_login

            found = await find_by_login(session, login)
            if found is not None:
                user = found
        event = LoginEvent(
            business_id=user.business_id if user else business_id,
            user_id=user.id if user else None,
            admin_id=admin_id,
            login=login.strip()[:150],
            method=method,
            success=success,
            reason=reason,
            ip=client_ip(request)[:64],
            device=device_of(agent),
            user_agent=agent,
            created_at=datetime.now(UTC),
        )
        session.add(event)
        await session.commit()
        return event


async def is_new_device(session: AsyncSession, event: LoginEvent) -> bool:
    """True when this admin (or user) never logged in before from this device and address."""
    who = LoginEvent.admin_id == event.admin_id if event.admin_id else LoginEvent.user_id == event.user_id
    seen = await session.scalar(
        select(LoginEvent.id).where(
            who,
            LoginEvent.success.is_(True),
            LoginEvent.id != event.id,
            LoginEvent.device == event.device,
            LoginEvent.ip == event.ip,
        )
    )
    return seen is None


async def prune(session: AsyncSession) -> int:
    from app.modules.privacy.retention import get_retention

    days = (await get_retention(session)).login_history_days
    cutoff = datetime.now(UTC) - timedelta(days=days)
    result = await session.execute(delete(LoginEvent).where(LoginEvent.created_at < cutoff))
    await session.commit()
    return int(getattr(result, "rowcount", 0) or 0)


# ---- lists ----


class LoginOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    login: str
    user_id: uuid.UUID | None
    user_name: str | None = None
    method: str
    success: bool
    reason: str | None
    reason_text: str | None = None
    ip: str
    device: str


class LoginPage(BaseModel):
    items: list[LoginOut]
    total: int
    page: int
    page_size: int
    failed_24h: int


async def shop_logins(
    session: AsyncSession,
    business_id: uuid.UUID,
    *,
    page: int,
    page_size: int,
    result: str | None = None,
    user_id: uuid.UUID | None = None,
) -> LoginPage:
    query = select(LoginEvent).where(LoginEvent.business_id == business_id)
    if result == "failed":
        query = query.where(LoginEvent.success.is_(False))
    elif result == "ok":
        query = query.where(LoginEvent.success.is_(True))
    if user_id:
        query = query.where(LoginEvent.user_id == user_id)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = list(
        await session.scalars(
            query.order_by(LoginEvent.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    )
    names = {}
    ids = {r.user_id for r in rows if r.user_id}
    if ids:
        names = dict(
            (await session.execute(select(User.id, User.name).where(User.id.in_(ids)))).tuples().all()
        )
    failed = await session.scalar(
        select(func.count()).where(
            LoginEvent.business_id == business_id,
            LoginEvent.success.is_(False),
            LoginEvent.created_at >= datetime.now(UTC) - timedelta(hours=24),
        )
    )
    return LoginPage(
        items=[
            LoginOut.model_validate(r).model_copy(
                update={
                    "user_name": names.get(r.user_id) if r.user_id else None,
                    "reason_text": REASONS.get(r.reason or "", r.reason),
                }
            )
            for r in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
        failed_24h=failed or 0,
    )
