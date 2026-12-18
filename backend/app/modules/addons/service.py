"""Turn add-ons on and off, check them, and price them on the monthly invoice."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.addons.models import Addon, BusinessAddon
from app.modules.addons.schemas import AddonUpdate, AdminAddonOut, AdminShopAddon, ShopAddonOut
from app.modules.admin.audit import audit
from app.modules.admin.models import AdminRole, PlatformAdmin
from app.modules.auth.models import Role, User
from app.modules.billing.models import SubscriptionStatus
from app.modules.billing.service import trial_is_over
from app.modules.business.models import Business
from app.modules.notifications.service import notify_admins

REWARDS = "rewards"
TIPS = "tips"
CARD_MACHINES = "card_machines"

DEFAULT_ADDONS: list[dict[str, object]] = [
    {
        "code": REWARDS,
        "name": "Reward points",
        "description": "Customers earn points on every sale and spend them for money off.",
        "price_monthly_cents": 1000,
        "sort_order": 1,
    },
    {
        "code": TIPS,
        "name": "Tips",
        "description": "Ask for a tip at checkout, with quick percent buttons.",
        "price_monthly_cents": 500,
        "sort_order": 2,
    },
    {
        "code": CARD_MACHINES,
        "name": "Card machines",
        "description": "Send the amount to a card machine next to the register (Valor / PAX).",
        "price_monthly_cents": 1500,
        "sort_order": 3,
    },
]


async def ensure_default_addons(session: AsyncSession) -> None:
    have = set(await session.scalars(select(Addon.code)))
    for data in DEFAULT_ADDONS:
        if data["code"] not in have:
            session.add(Addon(**data))
    await session.flush()


def in_trial(business: Business) -> bool:
    return business.subscription_status == SubscriptionStatus.Trialing and not trial_is_over(business)


async def has_addon(session: AsyncSession, business_id: uuid.UUID, code: str) -> bool:
    business = await session.get(Business, business_id)
    if business is None:
        return False
    if in_trial(business):
        return True
    return bool(
        await session.scalar(
            select(BusinessAddon.is_on).where(
                BusinessAddon.business_id == business_id, BusinessAddon.code == code
            )
        )
    )


async def require_addon(session: AsyncSession, business_id: uuid.UUID, code: str) -> None:
    if not await has_addon(session, business_id, code):
        name = next((str(a["name"]) for a in DEFAULT_ADDONS if a["code"] == code), code)
        addon = await session.get(Addon, code)
        raise AppError(
            402,
            "addon_required",
            f"{addon.name if addon else name} is an add-on. The owner can turn it on in Plan & billing > Add-ons.",
        )


async def _rows(session: AsyncSession, business_id: uuid.UUID) -> dict[str, BusinessAddon]:
    return {
        row.code: row
        for row in await session.scalars(
            select(BusinessAddon).where(BusinessAddon.business_id == business_id)
        )
    }


async def shop_addons(session: AsyncSession, business: Business) -> list[ShopAddonOut]:
    await ensure_default_addons(session)
    rows = await _rows(session, business.id)
    trial = in_trial(business)
    out = []
    for addon in await session.scalars(select(Addon).order_by(Addon.sort_order, Addon.name)):
        row = rows.get(addon.code)
        on = bool(row and row.is_on)
        if not addon.is_active and not on:
            continue
        out.append(
            ShopAddonOut(
                code=addon.code,
                name=addon.name,
                description=addon.description,
                price_monthly_cents=addon.price_monthly_cents,
                is_on=on,
                free=bool(row and row.free),
                in_trial=trial,
                usable=on or trial,
                available=addon.is_active,
                started_at=row.started_at if row and on else None,
            )
        )
    return out


def _switch(row: BusinessAddon, on: bool, who: str) -> None:
    now = datetime.now(UTC)
    if on and not row.is_on:
        row.started_at = now
        row.ended_at = None
    if not on and row.is_on:
        row.ended_at = now
    row.is_on = on
    row.changed_by = who


async def _row(session: AsyncSession, business_id: uuid.UUID, code: str) -> BusinessAddon:
    row = await session.scalar(
        select(BusinessAddon).where(BusinessAddon.business_id == business_id, BusinessAddon.code == code)
    )
    if row is None:
        row = BusinessAddon(business_id=business_id, code=code, is_on=False)
        session.add(row)
    return row


async def _addon(session: AsyncSession, code: str) -> Addon:
    await ensure_default_addons(session)
    addon = await session.get(Addon, code)
    if addon is None:
        raise AppError(404, "not_found", "Add-on not found.")
    return addon


async def switch_for_shop(session: AsyncSession, user: User, code: str, on: bool) -> list[ShopAddonOut]:
    """The owner turns an add-on on (added to the next invoices) or off."""
    if user.role != Role.Owner:
        raise AppError(403, "owner_only", "Only the shop owner can change add-ons.")
    business = await session.get(Business, user.business_id)
    assert business is not None
    addon = await _addon(session, code)
    row = await _row(session, business.id, code)
    if on and not addon.is_active and not row.is_on:
        raise AppError(409, "addon_unavailable", f"{addon.name} can't be added any more.")
    if row.is_on != on:
        _switch(row, on, f"{user.name} (shop)")
        price = "free" if row.free else f"${addon.price_monthly_cents / 100:,.2f}/month"
        await notify_admins(
            session,
            (AdminRole.SuperAdmin, AdminRole.Billing),
            kind="billing",
            title=f"Add-on {'on' if on else 'off'}: {addon.name}",
            body=f"{business.name} turned {addon.name} {'on' if on else 'off'} ({price}).",
            link=f"/admin/businesses/{business.id}",
        )
    await session.commit()
    return await shop_addons(session, business)


async def charges(session: AsyncSession, business_id: uuid.UUID) -> list[tuple[str, int]]:
    """What the monthly invoice adds: (add-on name, cents) for each paid add-on that is on."""
    rows = await session.execute(
        select(Addon.name, Addon.price_monthly_cents)
        .join(BusinessAddon, BusinessAddon.code == Addon.code)
        .where(
            BusinessAddon.business_id == business_id,
            BusinessAddon.is_on,
            BusinessAddon.free.is_(False),
            Addon.price_monthly_cents > 0,
        )
        .order_by(Addon.sort_order)
    )
    return [(name, cents) for name, cents in rows.all()]


# ---------- SaaS admin ----------


async def admin_list(session: AsyncSession) -> list[AdminAddonOut]:
    await ensure_default_addons(session)
    counts = {
        code: (shops, paying)
        for code, shops, paying in await session.execute(
            select(
                BusinessAddon.code,
                func.count(BusinessAddon.id),
                func.count(BusinessAddon.id).filter(BusinessAddon.free.is_(False)),
            )
            .where(BusinessAddon.is_on)
            .group_by(BusinessAddon.code)
        )
    }
    out = []
    for addon in await session.scalars(select(Addon).order_by(Addon.sort_order, Addon.name)):
        item = AdminAddonOut.model_validate(addon)
        item.shops, item.paying = counts.get(addon.code, (0, 0))
        out.append(item)
    return out


async def admin_update(
    session: AsyncSession, admin: PlatformAdmin, code: str, data: AddonUpdate
) -> AdminAddonOut:
    addon = await _addon(session, code)
    changes = data.model_dump(exclude_unset=True)
    for key, value in changes.items():
        if key == "name" and value is None:
            continue
        setattr(addon, key, value)
    audit(session, admin, "updated_addon", f"{addon.name}: {', '.join(changes) or 'nothing'}")
    await session.commit()
    return next(a for a in await admin_list(session) if a.code == code)


async def admin_shop(session: AsyncSession, business: Business) -> list[ShopAddonOut]:
    return await shop_addons(session, business)


async def admin_set_shop(
    session: AsyncSession, admin: PlatformAdmin, business: Business, code: str, data: AdminShopAddon
) -> list[ShopAddonOut]:
    addon = await _addon(session, code)
    row = await _row(session, business.id, code)
    _switch(row, data.on, admin.name)
    row.free = data.free
    state = ("on, free" if data.free else "on") if data.on else "off"
    audit(session, admin, "shop_addon", f"{addon.name}: {state}", business)
    await session.commit()
    return await shop_addons(session, business)
