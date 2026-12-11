"""SaaS admin side of plans and subscriptions."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.admin.audit import audit
from app.modules.admin.models import PlatformAdmin
from app.modules.billing import history
from app.modules.billing.models import Plan, SubscriptionStatus
from app.modules.billing.schemas import AdminPlanOut, PlanCreate, PlanUpdate, SubscriptionUpdate
from app.modules.billing.service import as_utc, ensure_default_plans
from app.modules.business.models import Business
from app.modules.notifications.service import Outbox, notify_owners

STATUS_LABELS = {
    "trialing": "Trial",
    "active": "Active",
    "past_due": "Payment due",
    "expired": "Trial ended",
    "canceled": "Canceled",
    "unpaid": "Blocked: unpaid",
}


async def list_plans(session: AsyncSession) -> list[AdminPlanOut]:
    await ensure_default_plans(session)
    await session.commit()
    counts = dict(
        (
            await session.execute(
                select(Business.plan_id, func.count(Business.id)).group_by(Business.plan_id)
            )
        ).all()
    )
    plans = await session.scalars(select(Plan).order_by(Plan.sort_order, Plan.price_monthly_cents))
    return [AdminPlanOut.model_validate(p).model_copy(update={"shops": counts.get(p.id, 0)}) for p in plans]


async def create_plan(session: AsyncSession, admin: PlatformAdmin, data: PlanCreate) -> AdminPlanOut:
    if await session.scalar(select(Plan.id).where(Plan.code == data.code)):
        raise AppError(409, "plan_exists", "A plan with this code already exists.")
    plan = Plan(**data.model_dump())
    session.add(plan)
    audit(
        session,
        admin,
        "created_plan",
        f"{plan.name} ({plan.code}), ${plan.price_monthly_cents / 100:,.2f}/month",
    )
    await session.commit()
    return AdminPlanOut.model_validate(plan)


async def update_plan(
    session: AsyncSession, admin: PlatformAdmin, plan_id: uuid.UUID, data: PlanUpdate
) -> AdminPlanOut:
    plan = await session.get(Plan, plan_id)
    if plan is None:
        raise AppError(404, "not_found", "Plan not found.")
    changes = data.model_dump(exclude_unset=True)
    for key in ("name", "price_monthly_cents", "is_public", "is_active", "sort_order"):
        if key in changes and changes[key] is None:
            changes.pop(key)
    edited = [key for key, value in changes.items() if getattr(plan, key) != value]
    for key, value in changes.items():
        setattr(plan, key, value)
    if edited:
        audit(session, admin, "changed_plan", f"{plan.name}: " + ", ".join(edited))
    await session.commit()
    shops = await session.scalar(select(func.count(Business.id)).where(Business.plan_id == plan.id)) or 0
    return AdminPlanOut.model_validate(plan).model_copy(update={"shops": shops})


async def update_subscription(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID, data: SubscriptionUpdate
) -> Business:
    business = await session.get(Business, business_id)
    if business is None:
        raise AppError(404, "not_found", "Business not found.")
    before = await history.snapshot(session, business)
    changes = data.model_dump(exclude_unset=True)
    notes = []
    outbox = Outbox()
    if changes.get("plan_id") is not None:
        plan = await session.get(Plan, changes["plan_id"])
        if plan is None:
            raise AppError(404, "not_found", "Plan not found.")
        if plan.id != business.plan_id:
            business.plan_id = plan.id
            notes.append(f"plan {plan.name}")
    if changes.get("trial_ends_at") is not None:
        ends = as_utc(changes["trial_ends_at"])
        assert ends is not None
        business.trial_ends_at = ends
        notes.append(f"trial ends {ends:%b %d, %Y}")
        # A new trial end in the future re-opens an ended trial.
        if ends > datetime.now(UTC) and business.subscription_status == SubscriptionStatus.Expired:
            business.subscription_status = SubscriptionStatus.Trialing
    if changes.get("status") is not None and changes["status"] != business.subscription_status:
        status = changes["status"]
        if status == SubscriptionStatus.Trialing:
            ends = as_utc(business.trial_ends_at)
            if ends is None or ends <= datetime.now(UTC):
                raise AppError(422, "trial_end_needed", "Set a trial end date in the future first.")
        business.subscription_status = status
        notes.append(f"status {STATUS_LABELS[status]}")
    if notes:
        await history.record(session, business, before)
        await notify_owners(
            session,
            business.id,
            kind="plan_changed",
            title="Your OpalPOS plan was updated",
            body="The OpalPOS team changed your plan: " + "; ".join(notes) + ".",
            link="/settings/plan",
            email=True,
            outbox=outbox,
        )
        audit(session, admin, "changed_subscription", "; ".join(notes), business)
    await session.commit()
    await outbox.send()
    return business
