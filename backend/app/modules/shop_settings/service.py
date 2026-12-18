"""Read and save a shop's settings sections and tax rates. Every query is limited to the user's business."""

import uuid
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.addons.service import REWARDS, TIPS, has_addon, require_addon
from app.modules.auth.models import User
from app.modules.business.models import Branch
from app.modules.shop_settings.models import ShopSettings, TaxRate, TaxRateBranch
from app.modules.shop_settings.schemas import (
    SECTIONS,
    PaymentSettings,
    ShopSettingsOut,
    TaxRateIn,
    TaxRateOut,
    TaxRateUpdate,
)

MAX_TAX_RATES = 30


async def _row(session: AsyncSession, business_id: uuid.UUID) -> ShopSettings | None:
    return await session.get(ShopSettings, business_id)


def _section(row: ShopSettings | None, name: str) -> BaseModel:
    stored: dict[str, Any] = getattr(row, name) if row else {}
    return SECTIONS[name].model_validate(stored or {})


async def get_settings(session: AsyncSession, user: User, *, with_notifications: bool) -> ShopSettingsOut:
    row = await _row(session, user.business_id)
    return ShopSettingsOut.model_validate(
        {
            "receipt": _section(row, "receipt"),
            "numbering": _section(row, "numbering"),
            "payments": _section(row, "payments"),
            "age_check": _section(row, "age_check"),
            "approvals": _section(row, "approvals"),
            "drawer": _section(row, "drawer"),
            "rewards": _section(row, "rewards"),
            "notifications": _section(row, "notifications") if with_notifications else None,
        }
    )


async def save_section(session: AsyncSession, user: User, name: str, data: dict[str, Any]) -> ShopSettingsOut:
    try:
        value = SECTIONS[name].model_validate(data)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        message = str(first["msg"]).removeprefix("Value error, ")
        raise AppError(422, "invalid_settings", f"{where}: {message}" if where else message) from exc
    if (
        isinstance(value, PaymentSettings)
        and value.tips.enabled
        and not await has_addon(session, user.business_id, TIPS)
    ):
        # Tips were on before the add-on ended: save the rest, with tips off. Turning them on needs it.
        before = PaymentSettings.model_validate(
            ((await _row(session, user.business_id)) or ShopSettings()).payments or {}
        )
        if not before.tips.enabled:
            await require_addon(session, user.business_id, TIPS)
        value.tips.enabled = False
    if name == "rewards":
        await require_addon(session, user.business_id, REWARDS)
    row = await _row(session, user.business_id)
    if row is None:
        row = ShopSettings(business_id=user.business_id)
        session.add(row)
    setattr(row, name, value.model_dump(mode="json"))
    await session.commit()
    return await get_settings(session, user, with_notifications=True)


# ---------- Taxes ----------


async def _out(session: AsyncSession, rates: list[TaxRate]) -> list[TaxRateOut]:
    branches: dict[uuid.UUID, list[uuid.UUID]] = {}
    if rates:
        links = await session.execute(
            select(TaxRateBranch.tax_rate_id, TaxRateBranch.branch_id).where(
                TaxRateBranch.tax_rate_id.in_([r.id for r in rates])
            )
        )
        for rate_id, branch_id in links:
            branches.setdefault(rate_id, []).append(branch_id)
    return [
        TaxRateOut(
            id=r.id,
            name=r.name,
            kind=r.kind,
            rate_type=r.rate_type,
            rate=r.rate,
            included_in_price=r.included_in_price,
            all_locations=r.all_locations,
            branch_ids=[] if r.all_locations else sorted(branches.get(r.id, []), key=str),
            is_active=r.is_active,
        )
        for r in rates
    ]


async def list_taxes(session: AsyncSession, user: User) -> list[TaxRateOut]:
    rates = await session.scalars(
        select(TaxRate)
        .where(TaxRate.business_id == user.business_id)
        .order_by(TaxRate.is_active.desc(), TaxRate.kind.desc(), TaxRate.name)
    )
    return await _out(session, list(rates))


async def _tax(session: AsyncSession, user: User, tax_id: uuid.UUID) -> TaxRate:
    rate = await session.get(TaxRate, tax_id)
    if rate is None or rate.business_id != user.business_id:
        raise AppError(404, "not_found", "Tax not found.")
    return rate


async def _check_name(session: AsyncSession, user: User, name: str, skip: uuid.UUID | None) -> None:
    query = select(TaxRate.id).where(
        TaxRate.business_id == user.business_id, func.lower(TaxRate.name) == name.lower()
    )
    if skip:
        query = query.where(TaxRate.id != skip)
    if await session.scalar(query):
        raise AppError(409, "tax_exists", "A tax with this name already exists.")


async def _set_branches(session: AsyncSession, user: User, rate: TaxRate, data: TaxRateIn) -> None:
    await session.execute(delete(TaxRateBranch).where(TaxRateBranch.tax_rate_id == rate.id))
    if data.all_locations:
        return
    wanted = set(data.branch_ids)
    found = set(
        await session.scalars(
            select(Branch.id).where(Branch.business_id == user.business_id, Branch.id.in_(wanted))
        )
    )
    if found != wanted:
        raise AppError(404, "not_found", "Location not found.")
    session.add_all(TaxRateBranch(tax_rate_id=rate.id, branch_id=branch_id) for branch_id in found)


def _apply(rate: TaxRate, data: TaxRateIn) -> None:
    rate.name = data.name.strip()
    rate.kind = data.kind
    rate.rate_type = data.rate_type
    rate.rate = data.rate
    rate.included_in_price = data.included_in_price
    rate.all_locations = data.all_locations


async def create_tax(session: AsyncSession, user: User, data: TaxRateIn) -> TaxRateOut:
    await _check_name(session, user, data.name.strip(), None)
    count = await session.scalar(
        select(func.count(TaxRate.id)).where(TaxRate.business_id == user.business_id)
    )
    if (count or 0) >= MAX_TAX_RATES:
        raise AppError(409, "too_many_taxes", f"A shop can have up to {MAX_TAX_RATES} taxes.")
    rate = TaxRate(business_id=user.business_id)
    _apply(rate, data)
    session.add(rate)
    await session.flush()
    await _set_branches(session, user, rate, data)
    await session.commit()
    return (await _out(session, [rate]))[0]


async def update_tax(session: AsyncSession, user: User, tax_id: uuid.UUID, data: TaxRateUpdate) -> TaxRateOut:
    rate = await _tax(session, user, tax_id)
    await _check_name(session, user, data.name.strip(), rate.id)
    _apply(rate, data)
    rate.is_active = data.is_active
    await _set_branches(session, user, rate, data)
    await session.commit()
    return (await _out(session, [rate]))[0]


async def delete_tax(session: AsyncSession, user: User, tax_id: uuid.UUID) -> None:
    # Sales will keep their own copy of the tax name and amount, so deleting never changes old receipts.
    rate = await _tax(session, user, tax_id)
    await session.delete(rate)
    await session.commit()
