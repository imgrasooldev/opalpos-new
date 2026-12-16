"""Refer a shop: each shop shares a link; when the new shop pays its first bill, both get credit.

Like Square / Shopify referral programs: a link with the shop's code (/register?ref=CODE), the new
shop is remembered at sign-up, and the reward is OpalPOS credit (used on the next invoices by
itself), given when the new shop's first payment is recorded. Admins set the amount, can turn the
program off, give the reward early, or reject a referral (for example the same owner twice).
"""

import secrets
import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.admin.models import PlatformAdmin
from app.modules.billing.models import CreditEntry
from app.modules.business.models import Business
from app.modules.notifications.service import notify_owners
from app.modules.platform.models import PlatformSetting
from app.modules.referrals.models import Referral, ReferralCode

SETTINGS_KEY = "referrals"
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
Status = Literal["signed_up", "rewarded", "rejected"]


class ReferralSettings(BaseModel):
    enabled: bool = True
    reward_cents: int = Field(default=5000, ge=0, le=100_000)  # each shop


def money(cents: int) -> str:
    return f"${cents / 100:,.2f}".replace(".00", "")


async def get_settings_(session: AsyncSession) -> ReferralSettings:
    row = await session.get(PlatformSetting, SETTINGS_KEY)
    return (
        ReferralSettings.model_validate(row.value)
        if row and isinstance(row.value, dict)
        else ReferralSettings()
    )


async def save_settings(
    session: AsyncSession, admin: PlatformAdmin, data: ReferralSettings
) -> ReferralSettings:
    from app.modules.admin.audit import audit

    row = await session.get(PlatformSetting, SETTINGS_KEY)
    value = data.model_dump(mode="json")
    if row is None:
        session.add(PlatformSetting(key=SETTINGS_KEY, value=value, updated_by=admin.name))
    else:
        row.value, row.updated_by = value, admin.name
    state = f"on, {money(data.reward_cents)} each" if data.enabled else "off"
    audit(session, admin, "changed_referrals", f"Referral program {state}")
    await session.commit()
    return data


def link_for(code: str) -> str:
    return f"{get_settings().app_url}/register?ref={code}"


async def code_of(session: AsyncSession, business_id: uuid.UUID) -> str:
    """The shop's code, made on first use."""
    row = await session.get(ReferralCode, business_id)
    if row is not None:
        return row.code
    while True:
        code = "".join(secrets.choice(ALPHABET) for _ in range(8))
        if await session.scalar(select(ReferralCode).where(ReferralCode.code == code)) is None:
            break
    session.add(ReferralCode(business_id=business_id, code=code))
    await session.flush()
    return code


async def on_signup(session: AsyncSession, business: Business, code: str | None) -> Referral | None:
    """Called inside the sign-up transaction. A wrong or old code is ignored (the sign-up still works)."""
    clean = (code or "").strip().upper()
    if not clean or not (await get_settings_(session)).enabled:
        return None
    owner = await session.scalar(select(ReferralCode).where(ReferralCode.code == clean))
    if owner is None or owner.business_id == business.id:
        return None
    referral = Referral(referrer_id=owner.business_id, referred_id=business.id, code=clean)
    session.add(referral)
    await session.flush()
    return referral


async def _reward(session: AsyncSession, referral: Referral, by: str) -> None:
    amount = (await get_settings_(session)).reward_cents
    referrer = await session.get(Business, referral.referrer_id)
    referred = await session.get(Business, referral.referred_id)
    referral.status = "rewarded"
    referral.rewarded_at = datetime.now(UTC)
    referral.reward_cents = amount
    if amount <= 0 or referrer is None or referred is None:
        return
    session.add_all(
        [
            CreditEntry(
                business_id=referrer.id,
                amount_cents=amount,
                reason=f"Referral reward: {referred.name} joined OpalPOS",
                created_by=by,
            ),
            CreditEntry(
                business_id=referred.id,
                amount_cents=amount,
                reason=f"Welcome credit: referred by {referrer.name}",
                created_by=by,
            ),
        ]
    )
    await notify_owners(
        session,
        referrer.id,
        kind="billing",
        title=f"You earned {money(amount)} credit",
        body=f"{referred.name} joined OpalPOS with your link. Thank you! The credit comes off your next bill.",
        link="/settings/plan",
    )
    await notify_owners(
        session,
        referred.id,
        kind="billing",
        title=f"{money(amount)} welcome credit added",
        body=f"Thanks for joining through {referrer.name}. The credit comes off your next bill.",
        link="/settings/plan",
    )


async def on_payment(session: AsyncSession, business_id: uuid.UUID, by: str) -> None:
    """A real payment from a referred shop: reward both shops once (not committed)."""
    referral = await session.scalar(
        select(Referral).where(Referral.referred_id == business_id, Referral.status == "signed_up")
    )
    if referral is not None:
        await _reward(session, referral, by)


# ---- the shop's own page ----


class MyReferral(BaseModel):
    name: str
    status: Status
    joined_at: datetime
    reward_cents: int


class ShopReferrals(BaseModel):
    enabled: bool
    code: str
    link: str
    reward_cents: int
    signed_up: int
    rewarded: int
    earned_cents: int
    shops: list[MyReferral]


async def shop_page(session: AsyncSession, business_id: uuid.UUID) -> ShopReferrals:
    settings = await get_settings_(session)
    code = await code_of(session, business_id)
    rows = (
        await session.execute(
            select(Referral, Business.name)
            .join(Business, Business.id == Referral.referred_id)
            .where(Referral.referrer_id == business_id, Referral.status != "rejected")
            .order_by(Referral.created_at.desc())
        )
    ).all()
    await session.commit()
    shops = [
        MyReferral(name=name, status=r.status, joined_at=r.created_at, reward_cents=r.reward_cents)
        for r, name in rows
    ]
    return ShopReferrals(
        enabled=settings.enabled,
        code=code,
        link=link_for(code),
        reward_cents=settings.reward_cents,
        signed_up=len(shops),
        rewarded=sum(s.status == "rewarded" for s in shops),
        earned_cents=sum(s.reward_cents for s in shops if s.status == "rewarded"),
        shops=shops,
    )


# ---- admin ----


class ReferralRow(BaseModel):
    id: uuid.UUID
    referrer_id: uuid.UUID
    referrer: str
    referred_id: uuid.UUID
    referred: str
    code: str
    status: Status
    created_at: datetime
    reward_cents: int
    rewarded_at: datetime | None
    note: str | None


class ReferralsPage(BaseModel):
    settings: ReferralSettings
    items: list[ReferralRow]
    total: int
    page: int
    page_size: int
    counts: dict[str, int]
    credit_given_cents: int
    top: list[dict[str, object]]


async def admin_page(
    session: AsyncSession, *, page: int = 1, page_size: int = 25, show: Status | Literal["all"] = "all"
) -> ReferralsPage:
    referrer = select(Business.id, Business.name).subquery()
    referred = select(Business.id, Business.name).subquery()
    base = (
        select(Referral, referrer.c.name, referred.c.name)
        .join(referrer, referrer.c.id == Referral.referrer_id)
        .join(referred, referred.c.id == Referral.referred_id)
    )
    counts = dict(
        (await session.execute(select(Referral.status, func.count()).group_by(Referral.status))).all()
    )
    query = base if show == "all" else base.where(Referral.status == show)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = (
        await session.execute(
            query.order_by(Referral.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    given = await session.scalar(
        select(func.coalesce(func.sum(Referral.reward_cents), 0)).where(Referral.status == "rewarded")
    )
    top_rows = (
        await session.execute(
            select(referrer.c.name, func.count())
            .select_from(Referral)
            .join(referrer, referrer.c.id == Referral.referrer_id)
            .where(Referral.status != "rejected")
            .group_by(referrer.c.name)
            .order_by(func.count().desc())
            .limit(5)
        )
    ).all()
    return ReferralsPage(
        settings=await get_settings_(session),
        items=[
            ReferralRow(
                id=r.id,
                referrer_id=r.referrer_id,
                referrer=a,
                referred_id=r.referred_id,
                referred=b,
                code=r.code,
                status=r.status,
                created_at=r.created_at,
                reward_cents=r.reward_cents,
                rewarded_at=r.rewarded_at,
                note=r.note,
            )
            for r, a, b in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
        counts={
            "all": sum(counts.values()),
            "signed_up": counts.get("signed_up", 0),
            "rewarded": counts.get("rewarded", 0),
            "rejected": counts.get("rejected", 0),
        },
        credit_given_cents=int(given or 0) * 2,
        top=[{"shop": name, "referrals": n} for name, n in top_rows],
    )


class Decision(BaseModel):
    action: Literal["reward", "reject"]
    note: str | None = Field(default=None, max_length=200)


async def decide(session: AsyncSession, admin: PlatformAdmin, referral_id: uuid.UUID, data: Decision) -> None:
    from app.modules.admin.audit import audit

    referral = await session.get(Referral, referral_id)
    if referral is None:
        raise AppError(404, "not_found", "Referral not found.")
    if referral.status != "signed_up":
        raise AppError(409, "already_decided", "This referral was already rewarded or rejected.")
    referred = await session.get(Business, referral.referred_id)
    name = referred.name if referred else "a shop"
    if data.action == "reward":
        await _reward(session, referral, admin.name)
        audit(session, admin, "rewarded_referral", f"{name}: {money(referral.reward_cents)} each", referred)
    else:
        referral.status = "rejected"
        audit(session, admin, "rejected_referral", f"{name}{': ' + data.note if data.note else ''}", referred)
    if data.note:
        referral.note = data.note.strip()
    await session.commit()
