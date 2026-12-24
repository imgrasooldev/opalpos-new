"""Plans, trials and plan limits."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Literal

from sqlalchemy import ColumnElement, and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.admin.models import AdminRole
from app.modules.auth.models import User
from app.modules.billing import history
from app.modules.billing.models import BLOCKED_STATUSES, Plan, SubscriptionStatus
from app.modules.business.models import Branch, Business
from app.modules.catalog.models import Product
from app.modules.notifications.service import Outbox, notify_admins, notify_owners

# Made the first time plans are needed (fresh database). Admins can edit them afterwards.
DEFAULT_PLANS: list[dict[str, object]] = [
    {
        "code": "starter",
        "name": "Starter",
        "description": "One store, a small team.",
        "price_monthly_cents": 2900,
        "max_branches": 1,
        "max_users": 3,
        "max_products": 2000,
        "sort_order": 1,
    },
    {
        "code": "growth",
        "name": "Growth",
        "description": "A few stores and a bigger team.",
        "price_monthly_cents": 5900,
        "max_branches": 3,
        "max_users": 10,
        "max_products": 10000,
        "sort_order": 2,
    },
    {
        "code": "pro",
        "name": "Pro",
        "description": "No limits.",
        "price_monthly_cents": 9900,
        "max_branches": None,
        "max_users": None,
        "max_products": None,
        "sort_order": 3,
    },
]

if TYPE_CHECKING:
    from app.modules.billing.schemas import SubscriptionBrief, SubscriptionOut

Resource = Literal["branches", "users", "products"]
LABELS: dict[Resource, tuple[str, str]] = {
    "branches": ("branch", "branches"),
    "users": ("user", "users"),
    "products": ("product", "products"),
}


def as_utc(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


async def ensure_default_plans(session: AsyncSession) -> None:
    if await session.scalar(select(func.count(Plan.id))):
        return
    for data in DEFAULT_PLANS:
        session.add(Plan(**data))
    await session.flush()


async def trial_plan(session: AsyncSession, code: str | None = None) -> Plan | None:
    await ensure_default_plans(session)
    return await session.scalar(select(Plan).where(Plan.code == (code or get_settings().trial_plan_code)))


async def chosen_plan(session: AsyncSession, plan_id: uuid.UUID, *, public_only: bool) -> Plan:
    """The plan picked while a shop is set up. Hidden plans are only for SaaS admins to give."""
    await ensure_default_plans(session)
    plan = await session.get(Plan, plan_id)
    if plan is None or not plan.is_active or (public_only and not plan.is_public):
        raise AppError(422, "bad_plan", "This plan is not available any more. Choose another one.")
    return plan


async def start_trial(session: AsyncSession, business: Business, plan: Plan | None = None) -> None:
    """New shop: trial on the plan it picked, or else the trial plan, for the trial days (the last two
    are set in SaaS admin > Settings). A shop waiting for approval has no end date yet: its days start when it is approved."""
    from app.modules.platform.service import get_platform_settings

    platform = await get_platform_settings(session)
    plan = plan or await trial_plan(session, platform.trial_plan_code)
    business.plan_id = plan.id if plan else None
    business.subscription_status = SubscriptionStatus.Trialing
    if business.approved_at is not None:
        business.trial_ends_at = datetime.now(UTC) + timedelta(days=platform.trial_days)
    await history.record(session, business, None)


def trial_is_over(business: Business, now: datetime | None = None) -> bool:
    ends = as_utc(business.trial_ends_at)
    return (
        business.subscription_status == SubscriptionStatus.Trialing
        and ends is not None
        and ends <= (now or datetime.now(UTC))
    )


async def on_free_plan(session: AsyncSession, business: Business) -> bool:
    """A plan that costs nothing has nothing to pay for, so its shops keep running after the trial."""
    plan = await session.get(Plan, business.plan_id) if business.plan_id else None
    return plan is not None and plan.price_monthly_cents == 0


async def refresh_status(session: AsyncSession, business: Business) -> None:
    """End a trial that is over straight away (the hourly job does the same for all)."""
    if trial_is_over(business):
        outbox = Outbox()
        await _end_trial(session, business, outbox)
        await session.commit()
        await outbox.send()


async def _end_trial(session: AsyncSession, business: Business, outbox: Outbox) -> None:
    """The shop is blocked until it has a plan; on a free plan it simply stays open."""
    before = await history.snapshot(session, business)
    free = await on_free_plan(session, business)
    business.subscription_status = SubscriptionStatus.Active if free else SubscriptionStatus.Expired
    await history.record(session, business, before)
    ends = as_utc(business.trial_ends_at)
    day = f"{ends:%Y%m%d}" if ends else "none"
    if free:
        await notify_owners(
            session,
            business.id,
            kind="trial_ended",
            title="Your free trial has ended, your shop stays open",
            body="You are on a free plan, so nothing is due. Add-ons you did not turn on are off now.",
            link="/settings/plan",
            key=f"trial_ended:{day}",
            email=True,
            outbox=outbox,
        )
        return
    await notify_owners(
        session,
        business.id,
        kind="trial_ended",
        level="warning",
        title="Your free trial has ended",
        body="Choose a plan to keep using OpalPOS. Your data is safe.",
        link="/settings/plan",
        key=f"trial_ended:{day}",
        email=True,
        outbox=outbox,
    )
    await notify_admins(
        session,
        [AdminRole.SuperAdmin, AdminRole.Billing],
        kind="trial_ended",
        title=f"Trial ended: {business.name}",
        body="The shop is blocked until it has a plan.",
        link=f"/admin/businesses/{business.id}",
        key=f"trial_ended:{business.id}:{day}",
    )


def live_status(now: datetime) -> ColumnElement[str]:
    """The plan status as of now. A trial whose end has passed counts as expired (or active, on a free
    plan) straight away, not only after the hourly job has caught up with it."""
    over = and_(
        Business.subscription_status == SubscriptionStatus.Trialing,
        Business.trial_ends_at.is_not(None),
        Business.trial_ends_at <= now,
    )
    free = Business.plan_id.in_(select(Plan.id).where(Plan.price_monthly_cents == 0))
    return case(
        (and_(over, free), SubscriptionStatus.Active.value),
        (over, SubscriptionStatus.Expired.value),
        else_=Business.subscription_status,
    )


def shown_status(business: Business, plan: Plan | None) -> SubscriptionStatus:
    """live_status for one shop already loaded, with its plan."""
    if trial_is_over(business):
        if plan is not None and plan.price_monthly_cents == 0:
            return SubscriptionStatus.Active
        return SubscriptionStatus.Expired
    return SubscriptionStatus(business.subscription_status)


def is_blocked(business: Business) -> bool:
    return business.approved_at is None or business.subscription_status in BLOCKED_STATUSES


async def expire_trials(session: AsyncSession) -> int:
    now = datetime.now(UTC)
    businesses = list(
        await session.scalars(
            select(Business).where(
                Business.subscription_status == SubscriptionStatus.Trialing,
                Business.trial_ends_at.is_not(None),
                Business.trial_ends_at <= now,
            )
        )
    )
    outbox = Outbox()
    for business in businesses:
        await _end_trial(session, business, outbox)
    await session.commit()
    await outbox.send()
    return len(businesses)


REMIND_DAYS = 3


async def remind_trials_ending(session: AsyncSession) -> int:
    """Tell owners their trial ends within REMIND_DAYS days (once per trial end date)."""
    now = datetime.now(UTC)
    businesses = await session.scalars(
        select(Business).where(
            Business.is_active,
            Business.subscription_status == SubscriptionStatus.Trialing,
            Business.trial_ends_at > now,
            Business.trial_ends_at <= now + timedelta(days=REMIND_DAYS),
        )
    )
    outbox = Outbox()
    sent = 0
    for business in businesses:
        ends = as_utc(business.trial_ends_at)
        assert ends is not None
        days = max(1, -(-int((ends - now).total_seconds()) // 86400))
        free = await on_free_plan(session, business)
        sent += await notify_owners(
            session,
            business.id,
            kind="trial_ending",
            level="warning",
            title=f"Your free trial ends in {days} day{'s' if days > 1 else ''}",
            body=f"It ends on {ends:%B %d}. "
            + (
                "Your shop stays open on its free plan. Turn on the add-ons you want to keep."
                if free
                else "Choose a plan so your shop keeps running."
            ),
            link="/settings/plan",
            key=f"trial_ending:{ends:%Y%m%d}",
            email=True,
            outbox=outbox,
        )
    await session.commit()
    await outbox.send()
    return sent


async def usage(session: AsyncSession, business_id: object) -> dict[Resource, int]:
    branches = await session.scalar(
        select(func.count(Branch.id)).where(Branch.business_id == business_id, Branch.is_active)
    )
    users = await session.scalar(
        select(func.count(User.id)).where(User.business_id == business_id, User.is_active)
    )
    products = await session.scalar(
        select(func.count(Product.id)).where(Product.business_id == business_id, Product.is_active)
    )
    return {"branches": branches or 0, "users": users or 0, "products": products or 0}


async def check_limit(
    session: AsyncSession, business_id: object, resource: Resource, adding: int = 1
) -> None:
    """Raise plan_limit if adding would go over the business's plan. No plan = no limit."""
    business = await session.get(Business, business_id)
    if business is None or business.plan_id is None:
        return
    plan = await session.get(Plan, business.plan_id)
    if plan is None:
        return
    limit = getattr(plan, f"max_{resource}")
    if limit is None:
        return
    used = (await usage(session, business_id))[resource]
    if used + adding > limit:
        one, many = LABELS[resource]
        raise AppError(
            403,
            "plan_limit",
            f"Your {plan.name} plan allows {limit} {one if limit == 1 else many}. Upgrade your plan to add more.",
        )


async def brief(session: AsyncSession, business: Business) -> SubscriptionBrief:
    from app.modules.billing.schemas import SubscriptionBrief

    plan = await session.get(Plan, business.plan_id) if business.plan_id else None
    ends = as_utc(business.trial_ends_at)
    days_left = None
    if business.subscription_status == SubscriptionStatus.Trialing and ends is not None:
        days_left = max(0, -(-int((ends - datetime.now(UTC)).total_seconds()) // 86400))
    return SubscriptionBrief(
        status=business.subscription_status,
        plan_name=plan.name if plan else None,
        trial_ends_at=ends,
        days_left=days_left,
        blocked=is_blocked(business),
        pending=business.approved_at is None,
        free_plan=plan is not None and plan.price_monthly_cents == 0,
    )


async def subscription(session: AsyncSession, business: Business) -> SubscriptionOut:
    from app.modules.billing.schemas import PlanOut, SubscriptionOut, Usage

    plan = await session.get(Plan, business.plan_id) if business.plan_id else None
    return SubscriptionOut(
        **(await brief(session, business)).model_dump(),
        plan=PlanOut.model_validate(plan) if plan else None,
        usage=Usage(**await usage(session, business.id)),
    )


async def public_plans(session: AsyncSession) -> list[Plan]:
    await ensure_default_plans(session)
    await session.commit()
    return list(
        await session.scalars(
            select(Plan)
            .where(Plan.is_public, Plan.is_active)
            .order_by(Plan.sort_order, Plan.price_monthly_cents)
        )
    )
