"""Onboarding: how far each shop got with setting up OpalPOS.

Worked out from the shop's own data (no extra table): a step is done when the shop has the
thing (an address, a tax rate, a product...). Rows a SaaS admin made while "opened as owner"
don't count. A shop is "stuck" when it signed up more than STUCK_AFTER_DAYS ago and is not
done yet.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.admin.audit import audit
from app.modules.admin.models import AdminAction, PlatformAdmin
from app.modules.auth.models import Role, User
from app.modules.billing.models import SubscriptionStatus
from app.modules.business.models import Business
from app.modules.catalog.models import Product
from app.modules.customers.models import Customer
from app.modules.inventory.models import StockMovement
from app.modules.notifications.service import owners_of
from app.modules.notifications.shop_emails import HELP, SIGN_OFF, _login_url
from app.modules.registers.models import DrawerSession, Register
from app.modules.shop_settings.models import TaxRate

STUCK_AFTER_DAYS = 3
NUDGE_EVERY = timedelta(days=1)

# key, label, where in the shop it's done
STEPS: list[tuple[str, str, str]] = [
    ("profile", "Add the shop's address", "/settings/business"),
    ("logo", "Add a logo for receipts", "/settings/business"),
    ("tax", "Set up sales tax", "/settings/taxes"),
    ("product", "Add products", "/items"),
    ("stock", "Add stock counts", "/inventory"),
    ("register", "Set up a register", "/settings/registers"),
    ("staff", "Add a team member", "/users"),
    ("customer", "Add a customer", "/customers"),
    ("drawer", "Open a register for the day", "/registers"),
]
STEP_KEYS = [key for key, _, _ in STEPS]
STEP_LABELS = {key: label for key, label, _ in STEPS}

Filter = Literal["all", "stuck", "done", "not_done"]


class StepOut(BaseModel):
    key: str
    label: str
    done: bool
    done_at: datetime | None


class ShopOnboarding(BaseModel):
    id: uuid.UUID
    name: str
    status: str
    created_at: datetime
    done: int
    total: int
    percent: int
    stuck: bool
    next_step: str | None
    steps: list[StepOut]
    last_nudged_at: datetime | None = None


class FunnelStep(BaseModel):
    key: str
    label: str
    shops: int
    percent: int


class OnboardingPage(BaseModel):
    items: list[ShopOnboarding]
    total: int
    page: int
    page_size: int
    counts: dict[str, int]  # all / stuck / done / not_done
    funnel: list[FunnelStep]


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value if value.tzinfo else value.replace(tzinfo=UTC)


async def _first_times(session: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[str, dict[uuid.UUID, Any]]:
    """For each step, the first time each shop did it (business id -> time)."""

    async def first(model: Any, time_col: Any, *extra: Any) -> dict[uuid.UUID, Any]:
        query = (
            select(model.business_id, func.min(time_col))
            .where(model.business_id.in_(ids), *extra)
            .group_by(model.business_id)
        )
        if hasattr(model, "admin_temp_until"):
            query = query.where(model.admin_temp_until.is_(None))
        return {row[0]: row[1] for row in (await session.execute(query)).all()}

    return {
        "tax": await first(TaxRate, TaxRate.created_at),
        "product": await first(Product, Product.created_at),
        "stock": await first(StockMovement, StockMovement.created_at),
        "register": await first(Register, Register.created_at),
        "staff": await first(User, User.created_at, User.role != Role.Owner),
        "customer": await first(Customer, Customer.created_at),
        "drawer": await first(DrawerSession, DrawerSession.opened_at),
    }


def _shop(business: Business, times: dict[str, dict[uuid.UUID, Any]], now: datetime) -> ShopOnboarding:
    steps: list[StepOut] = []
    for key, label, _ in STEPS:
        if key == "profile":
            done_at = business.updated_at if (business.address_line1 and business.city) else None
        elif key == "logo":
            done_at = business.updated_at if business.logo else None
        else:
            done_at = times[key].get(business.id)
        steps.append(StepOut(key=key, label=label, done=done_at is not None, done_at=_utc(done_at)))
    done = sum(step.done for step in steps)
    created = _utc(business.created_at) or now
    return ShopOnboarding(
        id=business.id,
        name=business.name,
        status=business.subscription_status,
        created_at=created,
        done=done,
        total=len(steps),
        percent=round(done * 100 / len(steps)),
        stuck=done < len(steps) and now - created > timedelta(days=STUCK_AFTER_DAYS),
        next_step=next((step.label for step in steps if not step.done), None),
        steps=steps,
    )


async def _shops(session: AsyncSession, query: Any) -> list[ShopOnboarding]:
    businesses = list(await session.scalars(query))
    if not businesses:
        return []
    times = await _first_times(session, [b.id for b in businesses])
    now = datetime.now(UTC)
    nudges = await _last_nudges(session, [b.id for b in businesses])
    return [_shop(b, times, now).model_copy(update={"last_nudged_at": nudges.get(b.id)}) for b in businesses]


async def onboarding_page(
    session: AsyncSession, *, page: int = 1, page_size: int = 20, show: Filter = "all", q: str = ""
) -> OnboardingPage:
    """Shops still in trial or paying, newest first."""
    query = select(Business).where(
        Business.subscription_status.in_(
            [SubscriptionStatus.Trialing, SubscriptionStatus.Active, SubscriptionStatus.PastDue]
        ),
        Business.delete_after.is_(None),
    )
    if q.strip():
        query = query.where(Business.name.ilike(f"%{q.strip()}%"))
    shops = await _shops(session, query.order_by(Business.created_at.desc()))
    counts = {
        "all": len(shops),
        "stuck": sum(s.stuck for s in shops),
        "done": sum(s.done == s.total for s in shops),
        "not_done": sum(s.done < s.total for s in shops),
    }
    funnel = [
        FunnelStep(
            key=key,
            label=label,
            shops=(n := sum(next(st for st in s.steps if st.key == key).done for s in shops)),
            percent=round(n * 100 / len(shops)) if shops else 0,
        )
        for key, label, _ in STEPS
    ]
    picked = {
        "all": shops,
        "stuck": [s for s in shops if s.stuck],
        "done": [s for s in shops if s.done == s.total],
        "not_done": [s for s in shops if s.done < s.total],
    }[show]
    start = (page - 1) * page_size
    return OnboardingPage(
        items=picked[start : start + page_size],
        total=len(picked),
        page=page,
        page_size=page_size,
        counts=counts,
        funnel=funnel,
    )


async def shop_onboarding(session: AsyncSession, business_id: uuid.UUID) -> ShopOnboarding:
    shops = await _shops(session, select(Business).where(Business.id == business_id))
    if not shops:
        raise AppError(404, "not_found", "Business not found.")
    return shops[0]


# ---- reminder email to the owner ----


async def _last_nudges(session: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, datetime]:
    rows = await session.execute(
        select(AdminAction.business_id, func.max(AdminAction.created_at))
        .where(AdminAction.action == "sent_setup_reminder", AdminAction.business_id.in_(ids))
        .group_by(AdminAction.business_id)
    )
    return {row[0]: v for row in rows.all() if row[0] and (v := _utc(row[1]))}


def reminder_email(owner: User, business: Business, shop: ShopOnboarding) -> tuple[str, str]:
    base = _login_url(business).removesuffix("/login")
    left = [step for step in shop.steps if not step.done]
    links = {key: path for key, _, path in STEPS}
    lines = [
        f"Hi {owner.name},",
        "",
        f'You\'re {shop.percent}% of the way to having "{business.name}" ready to sell on OpalPOS.',
        f"{len(left)} step{'s' if len(left) != 1 else ''} left:",
        "",
        *[f"  - {step.label}: {base}{links[step.key]}" for step in left],
        "",
        "Each one takes a few minutes. Need a hand? We can help you set up, import your products "
        "from a spreadsheet, or walk your team through the register.",
        "",
        HELP,
        "",
        SIGN_OFF,
    ]
    return (
        f"{len(left)} step{'s' if len(left) != 1 else ''} left to finish setting up {business.name}",
        "\n".join(lines),
    )


async def send_reminder(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID
) -> tuple[list[tuple[str, str, str]], ShopOnboarding]:
    """Emails for the shop's owners (to, subject, body). Once a day per shop at most."""
    business = await session.get(Business, business_id)
    if business is None:
        raise AppError(404, "not_found", "Business not found.")
    shop = await shop_onboarding(session, business_id)
    if shop.done == shop.total:
        raise AppError(409, "already_done", "This shop has finished setting up.")
    if shop.last_nudged_at and datetime.now(UTC) - shop.last_nudged_at < NUDGE_EVERY:
        raise AppError(429, "too_soon", "A reminder was already sent in the last 24 hours.")
    owners = [o for o in await owners_of(session, business_id) if o.email]
    if not owners:
        raise AppError(422, "no_email", "The owner has no email address.")
    mails = [(o.email or "", *reminder_email(o, business, shop)) for o in owners]
    audit(
        session,
        admin,
        "sent_setup_reminder",
        f"{shop.total - shop.done} steps left, to {', '.join(o.email or '' for o in owners)}",
        business,
    )
    await session.commit()
    return mails, shop
