"""Plans, trials and plan limits."""

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.billing.models import BLOCKED_STATUSES, Plan, SubscriptionStatus
from app.modules.business.models import Branch, Business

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


async def trial_plan(session: AsyncSession) -> Plan | None:
    await ensure_default_plans(session)
    code = get_settings().trial_plan_code
    return await session.scalar(select(Plan).where(Plan.code == code))


async def start_trial(session: AsyncSession, business: Business) -> None:
    """New sign-up: trial on the trial plan for trial_days."""
    plan = await trial_plan(session)
    business.plan_id = plan.id if plan else None
    business.subscription_status = SubscriptionStatus.Trialing
    business.trial_ends_at = datetime.now(UTC) + timedelta(days=get_settings().trial_days)


def trial_is_over(business: Business, now: datetime | None = None) -> bool:
    ends = as_utc(business.trial_ends_at)
    return (
        business.subscription_status == SubscriptionStatus.Trialing
        and ends is not None
        and ends <= (now or datetime.now(UTC))
    )


async def refresh_status(session: AsyncSession, business: Business) -> None:
    """Turn an ended trial into expired straight away (the hourly job does the same for all)."""
    if trial_is_over(business):
        business.subscription_status = SubscriptionStatus.Expired
        await session.commit()


def is_blocked(business: Business) -> bool:
    return business.subscription_status in BLOCKED_STATUSES


async def expire_trials(session: AsyncSession) -> int:
    now = datetime.now(UTC)
    businesses = await session.scalars(
        select(Business).where(
            Business.subscription_status == SubscriptionStatus.Trialing,
            Business.trial_ends_at.is_not(None),
            Business.trial_ends_at <= now,
        )
    )
    count = 0
    for business in businesses:
        business.subscription_status = SubscriptionStatus.Expired
        count += 1
    await session.commit()
    return count


async def usage(session: AsyncSession, business_id: object) -> dict[Resource, int]:
    branches = await session.scalar(
        select(func.count(Branch.id)).where(Branch.business_id == business_id, Branch.is_active)
    )
    users = await session.scalar(
        select(func.count(User.id)).where(User.business_id == business_id, User.is_active)
    )
    # Products come with milestone 3.
    return {"branches": branches or 0, "users": users or 0, "products": 0}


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
