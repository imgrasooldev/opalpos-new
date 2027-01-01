"""Internet addresses that typed too many wrong activation codes, and freeing them. The lock is on the
address because a device has no name before it is activated."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import throttle
from app.modules.auth.models import LoginEvent
from app.modules.business.models import Business

RULES = (throttle.ACTIVATE_IP, throttle.ACTIVATE_IP_BUSY)
KNOWN_FOR = timedelta(days=30)


async def locked_until(session: AsyncSession, ip: str) -> datetime | None:
    address = throttle.network_of(ip)
    found = await throttle.locked_until(session, [(rule, address) for rule in RULES])
    return datetime.fromtimestamp(found[address], UTC) if address in found else None


async def free(session: AsyncSession, address: str) -> None:
    """The caller commits."""
    for rule in RULES:
        await throttle.clear(session, rule, address)


async def free_own(session: AsyncSession, ip: str) -> None:
    """A shop frees the address it is asking from, a few times an hour: codes are short."""
    if await locked_until(session, ip) is None:
        return
    address = throttle.network_of(ip)
    await throttle.attempt(session, throttle.CODES_RESET, address)
    await free(session, address)
    await session.commit()


async def locked_addresses(session: AsyncSession) -> dict[str, datetime]:
    """Longest wait first."""
    found: dict[str, int] = {}
    for rule in RULES:
        for address, until in (await throttle.all_locked(session, rule)).items():
            found[address] = max(until, found.get(address, 0))
    return {a: datetime.fromtimestamp(t, UTC) for a, t in sorted(found.items(), key=lambda row: -row[1])}


async def shops_at(session: AsyncSession, addresses: list[str]) -> dict[str, list[str]]:
    """Which shops logged in from these addresses lately, to know whose they are."""
    if not addresses:
        return {}
    # An IPv6 address is locked with its whole network, so those are compared below.
    has_networks = any("/" in address for address in addresses)
    here = or_(LoginEvent.ip.in_(addresses), LoginEvent.ip.contains(":") if has_networks else false())
    rows = await session.execute(
        select(LoginEvent.ip, Business.name)
        .join(Business, Business.id == LoginEvent.business_id)
        .where(here, LoginEvent.success, LoginEvent.created_at >= datetime.now(UTC) - KNOWN_FOR)
        .distinct()
        .order_by(Business.name)
    )
    shops: dict[str, list[str]] = {}
    for ip, name in rows:
        names = shops.setdefault(throttle.network_of(ip), [])
        if name not in names:
            names.append(name)
    return shops
