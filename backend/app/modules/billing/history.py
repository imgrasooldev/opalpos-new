"""Writes a SubscriptionEvent each time a shop's subscription changes, for MRR and churn reports.

Take a snapshot before changing a business, change it, then call record() with that snapshot.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.billing.models import Plan, SubscriptionEvent, SubscriptionStatus
from app.modules.business.models import Business

PAYING = {SubscriptionStatus.Active, SubscriptionStatus.PastDue}
WAS_TRYING = {SubscriptionStatus.Trialing, SubscriptionStatus.Expired}


@dataclass(frozen=True)
class Snapshot:
    status: str | None
    plan_id: uuid.UUID | None
    mrr_cents: int


async def mrr_of(session: AsyncSession, business: Business) -> int:
    """Monthly revenue from a shop: its plan price while it pays and is not suspended."""
    if not business.is_active or business.subscription_status not in PAYING or business.plan_id is None:
        return 0
    plan = await session.get(Plan, business.plan_id)
    return plan.price_monthly_cents if plan else 0


async def snapshot(session: AsyncSession, business: Business) -> Snapshot:
    return Snapshot(business.subscription_status, business.plan_id, await mrr_of(session, business))


def kind_of(before: Snapshot | None, after: Snapshot) -> str:
    if before is None:
        if after.status == SubscriptionStatus.Trialing:
            return "trial_started"
        return "new" if after.mrr_cents else "changed"
    if before.mrr_cents == 0 and after.mrr_cents > 0:
        return "converted" if before.status in WAS_TRYING else "reactivated"
    if before.mrr_cents > 0 and after.mrr_cents == 0:
        return "churned"
    if before.mrr_cents > 0:
        if after.mrr_cents > before.mrr_cents:
            return "upgraded"
        if after.mrr_cents < before.mrr_cents:
            return "downgraded"
        return "changed"
    if before.status == SubscriptionStatus.Trialing and after.status == SubscriptionStatus.Expired:
        return "trial_ended"
    if after.status == SubscriptionStatus.Trialing and before.status != SubscriptionStatus.Trialing:
        return "trial_started"
    return "changed"


async def record(session: AsyncSession, business: Business, before: Snapshot | None) -> None:
    """Add an event if the subscription really changed (nothing is written for no change)."""
    after = await snapshot(session, business)
    if before == after:
        return
    if business.id is None:
        business.id = uuid.uuid7()
    kind = kind_of(before, after)
    if kind == "reactivated" and not await _paid_before(session, business.id):
        kind = "new"  # its first paid plan, not a comeback
    session.add(
        SubscriptionEvent(
            business_id=business.id,
            business_name=business.name,
            kind=kind,
            status=after.status,
            plan_id=after.plan_id,
            mrr_before_cents=before.mrr_cents if before else 0,
            mrr_after_cents=after.mrr_cents,
        )
    )


async def _paid_before(session: AsyncSession, business_id: uuid.UUID) -> bool:
    paid = await session.scalar(
        select(SubscriptionEvent.id)
        .where(SubscriptionEvent.business_id == business_id, SubscriptionEvent.mrr_after_cents > 0)
        .limit(1)
    )
    return paid is not None


def record_deleted(session: AsyncSession, business: Business, before: Snapshot) -> None:
    """A deleted shop: a paying one counts as churn."""
    session.add(
        SubscriptionEvent(
            business_id=business.id,
            business_name=business.name,
            kind="churned" if before.mrr_cents else "deleted",
            status=None,
            plan_id=None,
            mrr_before_cents=before.mrr_cents,
            mrr_after_cents=0,
        )
    )
