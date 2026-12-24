"""Every shop's registers in one place (Admin → Registers): online now, last seen, app version.

A register is a browser that was paired with a code. "Online" means it talked to the API in the
last ONLINE_MINUTES. The app version is the web build (git commit) its tab has loaded, sent with
each visit to the register page; a tab that was never reloaded after a release shows an old one.
The current build comes from the admin's own page (the latest release it loaded).
"""

import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import throttle
from app.core.errors import AppError
from app.modules.admin.audit import audit
from app.modules.admin.models import PlatformAdmin
from app.modules.auth.models import LoginEvent
from app.modules.business.models import Branch, Business
from app.modules.registers import locks
from app.modules.registers.models import DrawerSession, Register

ONLINE_MINUTES = 10
QUIET_DAYS = 7
Show = Literal["all", "online", "offline", "quiet", "unpaired", "outdated"]
VERSION = re.compile(r"^[A-Za-z0-9._-]{1,40}$")


class DeviceRow(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID
    shop: str
    branch: str
    name: str
    device_name: str | None
    browser: str | None
    app_version: str | None
    paired: bool
    paired_at: datetime | None
    last_seen_at: datetime | None
    online: bool
    outdated: bool
    drawer_open: bool
    is_active: bool
    locked_until: datetime | None  # too many wrong PINs on it


class LockedAddress(BaseModel):
    """An internet address that typed too many wrong activation codes."""

    address: str
    locked_until: datetime
    shops: list[str]  # who logged in from there lately, to know whose it is


class AddressIn(BaseModel):
    address: str = Field(min_length=1, max_length=64)


class VersionCount(BaseModel):
    version: str
    registers: int
    current: bool


class DevicesPage(BaseModel):
    items: list[DeviceRow]
    total: int
    page: int
    page_size: int
    counts: dict[str, int]
    versions: list[VersionCount]
    locked_addresses: list[LockedAddress]
    online_minutes: int = ONLINE_MINUTES
    quiet_days: int = QUIET_DAYS


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


async def _locked_addresses(session: AsyncSession) -> list[LockedAddress]:
    locked = await throttle.locked_until(session, throttle.ACTIVATE_IP)
    if not locked:
        return []
    seen = await session.execute(
        select(LoginEvent.ip, Business.name)
        .join(Business, Business.id == LoginEvent.business_id)
        .where(LoginEvent.ip.in_(locked), LoginEvent.success)
        .distinct()
        .order_by(Business.name)
    )
    shops: dict[str, list[str]] = {}
    for ip, name in seen:
        shops.setdefault(ip, []).append(name)
    return [
        LockedAddress(address=ip, locked_until=until, shops=shops.get(ip, [])[:5])
        for ip, until in sorted(locked.items(), key=lambda item: item[1], reverse=True)
    ]


async def unlock_register(session: AsyncSession, admin: PlatformAdmin, register_id: uuid.UUID) -> None:
    register = await session.get(Register, register_id)
    if register is None:
        raise AppError(404, "not_found", "Register not found.")
    await locks.clear_pins(session, register.id)
    business = await session.get(Business, register.business_id)
    audit(session, admin, "register.unlock", register.name, business)
    await session.commit()


async def unlock_address(session: AsyncSession, admin: PlatformAdmin, address: str) -> None:
    """Activation codes can be typed again from this address."""
    await throttle.clear(session, throttle.ACTIVATE_IP, address)
    audit(session, admin, "activation.unlock", address)
    await session.commit()


async def devices_page(
    session: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 25,
    show: Show = "all",
    q: str = "",
    current: str = "",
) -> DevicesPage:
    """Registers of live shops (not deleted, no admin test rows), most recently seen first."""
    current = current if VERSION.match(current or "") and current != "dev" else ""
    query = (
        select(Register, Business.name, Branch.name)
        .join(Business, Business.id == Register.business_id)
        .join(Branch, Branch.id == Register.branch_id)
        .where(Register.admin_temp_until.is_(None), Business.delete_after.is_(None))
    )
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.where(
            Business.name.ilike(like) | Register.name.ilike(like) | Register.device_name.ilike(like)
        )
    rows = (await session.execute(query)).all()
    open_drawers = set(
        await session.scalars(select(DrawerSession.register_id).where(DrawerSession.closed_at.is_(None)))
    )
    pins = await locks.pin_locks(session)
    now = datetime.now(UTC)
    online_since = now - timedelta(minutes=ONLINE_MINUTES)
    quiet_since = now - timedelta(days=QUIET_DAYS)
    items = []
    for register, shop, branch in rows:
        seen = _utc(register.last_seen_at)
        paired = register.device_token_hash is not None
        items.append(
            DeviceRow(
                id=register.id,
                business_id=register.business_id,
                shop=shop,
                branch=branch,
                name=register.name,
                device_name=register.device_name,
                browser=register.browser,
                app_version=register.app_version,
                paired=paired,
                paired_at=_utc(register.paired_at),
                last_seen_at=seen,
                online=paired and seen is not None and seen >= online_since,
                outdated=bool(
                    paired and current and register.app_version and register.app_version != current
                ),
                drawer_open=register.id in open_drawers,
                is_active=register.is_active,
                locked_until=pins.get(register.id) if paired else None,
            )
        )
    items.sort(key=lambda d: d.last_seen_at or datetime.min.replace(tzinfo=UTC), reverse=True)

    def quiet(d: DeviceRow) -> bool:
        return d.paired and (d.last_seen_at is None or d.last_seen_at < quiet_since)

    groups: dict[str, list[DeviceRow]] = {
        "all": items,
        "online": [d for d in items if d.online],
        "offline": [d for d in items if d.paired and not d.online],
        "quiet": [d for d in items if quiet(d)],
        "unpaired": [d for d in items if not d.paired],
        "outdated": [d for d in items if d.outdated],
    }
    versions: dict[str, int] = {}
    for d in items:
        if d.paired and d.app_version and not quiet(d):
            versions[d.app_version] = versions.get(d.app_version, 0) + 1
    picked = groups[show]
    start = (page - 1) * page_size
    return DevicesPage(
        items=picked[start : start + page_size],
        total=len(picked),
        page=page,
        page_size=page_size,
        counts={key: len(value) for key, value in groups.items()},
        locked_addresses=await _locked_addresses(session),
        versions=[
            VersionCount(version=v, registers=n, current=v == current)
            for v, n in sorted(versions.items(), key=lambda kv: -kv[1])
        ],
    )
