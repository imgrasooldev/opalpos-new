"""Platform settings (sign-ups, trial, maintenance banner), feature flags and the audit log."""

import math
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.sorting import apply_sort
from app.modules.admin.audit import audit
from app.modules.admin.models import AdminAction, PlatformAdmin
from app.modules.billing.models import Plan
from app.modules.billing.schemas import PlanOut
from app.modules.business.models import Business
from app.modules.platform.models import FeatureFlag, FeatureFlagShop, PlatformSetting
from app.modules.platform.schemas import (
    AuditEntry,
    AuditPage,
    Banner,
    FeatureFlagCreate,
    FeatureFlagOut,
    FeatureFlagUpdate,
    PlatformSettingsOut,
    PlatformSettingsUpdate,
    PlatformStatus,
    ShopRef,
    SignupPlans,
)

LABELS = {
    "signups_open": "sign-ups",
    "trial_days": "trial days",
    "trial_plan_code": "trial plan",
    "banner_enabled": "banner",
    "banner_message": "banner message",
    "banner_level": "banner level",
    "banner_link": "banner link",
    "past_due_after_days": "payment due after (days late)",
    "block_after_days": "block after (days late)",
}


def _defaults() -> dict[str, Any]:
    config = get_settings()
    return {
        "signups_open": True,
        "trial_days": config.trial_days,
        "trial_plan_code": config.trial_plan_code,
        "banner_enabled": False,
        "banner_message": "",
        "banner_level": "info",
        "banner_link": None,
        "past_due_after_days": 3,
        "block_after_days": 30,
    }


async def get_platform_settings(session: AsyncSession) -> PlatformSettingsOut:
    values = _defaults()
    rows = list(await session.scalars(select(PlatformSetting)))
    for row in rows:
        if row.key in values:
            values[row.key] = row.value
    last = max(rows, key=lambda row: row.updated_at, default=None)
    return PlatformSettingsOut(
        **values,
        updated_at=last.updated_at if last else None,
        updated_by=last.updated_by if last else None,
    )


async def update_platform_settings(
    session: AsyncSession, admin: PlatformAdmin, data: PlatformSettingsUpdate
) -> PlatformSettingsOut:
    current = (await get_platform_settings(session)).model_dump()
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if k in LABELS}
    if "banner_message" in changes and changes["banner_message"] is not None:
        changes["banner_message"] = changes["banner_message"].strip()
    if "banner_link" in changes:
        changes["banner_link"] = (changes["banner_link"] or "").strip() or None
    for key in (
        "signups_open",
        "trial_days",
        "trial_plan_code",
        "banner_enabled",
        "banner_message",
        "banner_level",
        "past_due_after_days",
        "block_after_days",
    ):
        if key in changes and changes[key] is None:
            del changes[key]
    if "trial_plan_code" in changes:
        plan = await session.scalar(select(Plan).where(Plan.code == changes["trial_plan_code"]))
        if plan is None:
            raise AppError(422, "unknown_plan", "That plan doesn't exist.")
    after = {**current, **changes}
    if after["block_after_days"] <= after["past_due_after_days"]:
        raise AppError(422, "bad_overdue_days", 'Blocking must come after "payment due".')
    if after["banner_enabled"] and not after["banner_message"]:
        raise AppError(422, "banner_message_needed", "Write the banner message first.")
    changed = [key for key, value in changes.items() if current[key] != value]
    for key in changed:
        row = await session.get(PlatformSetting, key)
        if row is None:
            session.add(PlatformSetting(key=key, value=changes[key], updated_by=admin.name))
        else:
            row.value = changes[key]
            row.updated_by = admin.name
    if changed:
        audit(session, admin, "changed_settings", _describe(changed, after))
        await session.commit()
    return await get_platform_settings(session)


def _describe(keys: list[str], values: dict[str, Any]) -> str:
    parts = []
    for key in keys:
        value = values[key]
        if key == "signups_open":
            parts.append("sign-ups " + ("open" if value else "closed"))
        elif key == "banner_enabled":
            parts.append("banner " + ("on" if value else "off"))
        elif key == "banner_message":
            parts.append(f'banner message "{value}"')
        else:
            parts.append(f"{LABELS[key]} {value}")
    return "; ".join(parts)


async def platform_status(session: AsyncSession) -> PlatformStatus:
    values = await get_platform_settings(session)
    banner = None
    if values.banner_enabled and values.banner_message:
        banner = Banner(message=values.banner_message, level=values.banner_level, link=values.banner_link)
    return PlatformStatus(signups_open=values.signups_open, banner=banner)


async def signup_plans(session: AsyncSession) -> SignupPlans:
    from app.modules.billing.service import public_plans

    plans = await public_plans(session)
    values = await get_platform_settings(session)
    return SignupPlans(
        trial_days=values.trial_days,
        trial_plan_id=next((p.id for p in plans if p.code == values.trial_plan_code), None),
        plans=[PlanOut.model_validate(p) for p in plans],
    )


# Feature flags


async def _flag_out(session: AsyncSession, flags: list[FeatureFlag]) -> list[FeatureFlagOut]:
    ids = [flag.id for flag in flags]
    shops: dict[uuid.UUID, list[ShopRef]] = {flag_id: [] for flag_id in ids}
    if ids:
        rows = await session.execute(
            select(FeatureFlagShop.flag_id, Business.id, Business.name)
            .join(Business, Business.id == FeatureFlagShop.business_id)
            .where(FeatureFlagShop.flag_id.in_(ids))
            .order_by(Business.name)
        )
        for flag_id, business_id, name in rows:
            shops[flag_id].append(ShopRef(id=business_id, name=name))
    return [
        FeatureFlagOut.model_validate(flag).model_copy(update={"shops": shops[flag.id]}) for flag in flags
    ]


async def list_flags(session: AsyncSession) -> list[FeatureFlagOut]:
    return await _flag_out(
        session, list(await session.scalars(select(FeatureFlag).order_by(FeatureFlag.name)))
    )


async def _set_shops(session: AsyncSession, flag: FeatureFlag, shop_ids: list[uuid.UUID]) -> None:
    wanted = set(shop_ids)
    if wanted:
        found = set(await session.scalars(select(Business.id).where(Business.id.in_(wanted))))
        if found != wanted:
            raise AppError(404, "not_found", "One of the shops was not found.")
    await session.execute(delete(FeatureFlagShop).where(FeatureFlagShop.flag_id == flag.id))
    for business_id in wanted:
        session.add(FeatureFlagShop(flag_id=flag.id, business_id=business_id))


def _rollout_text(flag: FeatureFlag, shops: int) -> str:
    if flag.rollout == "selected":
        return f"on for {shops} shop{'s' if shops != 1 else ''}"
    return "on for every shop" if flag.rollout == "everyone" else "off"


async def create_flag(session: AsyncSession, admin: PlatformAdmin, data: FeatureFlagCreate) -> FeatureFlagOut:
    if await session.scalar(select(FeatureFlag.id).where(FeatureFlag.key == data.key)):
        raise AppError(409, "flag_exists", "A feature flag with this key already exists.")
    flag = FeatureFlag(
        key=data.key, name=data.name.strip(), description=data.description, rollout=data.rollout
    )
    session.add(flag)
    await session.flush()
    await _set_shops(session, flag, data.shop_ids)
    audit(
        session,
        admin,
        "created_flag",
        f"{flag.name} ({flag.key}): {_rollout_text(flag, len(set(data.shop_ids)))}",
    )
    await session.commit()
    return (await _flag_out(session, [flag]))[0]


async def _get_flag(session: AsyncSession, flag_id: uuid.UUID) -> FeatureFlag:
    flag = await session.get(FeatureFlag, flag_id)
    if flag is None:
        raise AppError(404, "not_found", "Feature flag not found.")
    return flag


async def update_flag(
    session: AsyncSession, admin: PlatformAdmin, flag_id: uuid.UUID, data: FeatureFlagUpdate
) -> FeatureFlagOut:
    flag = await _get_flag(session, flag_id)
    changes = data.model_dump(exclude_unset=True)
    for key in ("name", "description", "rollout"):
        if key in changes and (changes[key] is not None or key == "description"):
            setattr(flag, key, changes[key])
    if changes.get("shop_ids") is not None:
        await _set_shops(session, flag, changes["shop_ids"])
    await session.flush()
    shops = await session.scalar(select(func.count()).where(FeatureFlagShop.flag_id == flag.id)) or 0
    audit(session, admin, "changed_flag", f"{flag.name} ({flag.key}): {_rollout_text(flag, shops)}")
    await session.commit()
    await session.refresh(flag)
    return (await _flag_out(session, [flag]))[0]


async def delete_flag(session: AsyncSession, admin: PlatformAdmin, flag_id: uuid.UUID) -> None:
    flag = await _get_flag(session, flag_id)
    audit(session, admin, "deleted_flag", f"{flag.name} ({flag.key})")
    await session.execute(delete(FeatureFlagShop).where(FeatureFlagShop.flag_id == flag.id))
    await session.delete(flag)
    await session.commit()


async def shop_features(session: AsyncSession, business_id: uuid.UUID) -> list[str]:
    selected = select(FeatureFlagShop.flag_id).where(FeatureFlagShop.business_id == business_id)
    keys = await session.scalars(
        select(FeatureFlag.key)
        .where(
            or_(
                FeatureFlag.rollout == "everyone",
                (FeatureFlag.rollout == "selected") & FeatureFlag.id.in_(selected),
            )
        )
        .order_by(FeatureFlag.key)
    )
    return list(keys)


# Audit log


async def audit_log(
    session: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 50,
    admin_id: uuid.UUID | None = None,
    action: str | None = None,
    business_id: uuid.UUID | None = None,
    scope: str | None = None,
    q: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    sort: str | None = None,
) -> AuditPage:
    query = select(AdminAction)
    if admin_id:
        query = query.where(AdminAction.admin_id == admin_id)
    if action:
        query = query.where(AdminAction.action == action)
    if business_id:
        query = query.where(AdminAction.business_id == business_id)
    if scope == "platform":
        query = query.where(AdminAction.business_name.is_(None))
    elif scope == "shops":
        query = query.where(AdminAction.business_name.is_not(None))
    if q:
        like = f"%{q.strip()}%"
        query = query.where(
            or_(
                AdminAction.admin_name.ilike(like),
                AdminAction.business_name.ilike(like),
                AdminAction.detail.ilike(like),
            )
        )
    if since:
        query = query.where(AdminAction.created_at >= since)
    if until:
        query = query.where(AdminAction.created_at < until)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = await session.scalars(
        apply_sort(
            query,
            sort,
            {
                "when": AdminAction.created_at,
                "admin": func.lower(AdminAction.admin_name),
                "action": AdminAction.action,
                "shop": func.lower(AdminAction.business_name),
            },
            "-when",
            AdminAction.id,
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    actions = await session.scalars(select(AdminAction.action).distinct().order_by(AdminAction.action))
    admins = await session.execute(select(PlatformAdmin.id, PlatformAdmin.name).order_by(PlatformAdmin.name))
    return AuditPage(
        items=[AuditEntry.model_validate(item) for item in items],
        total=total,
        page=page,
        pages=max(1, math.ceil(total / page_size)),
        actions=list(actions),
        admins=[ShopRef(id=admin_id_, name=name) for admin_id_, name in admins],
    )
