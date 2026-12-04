"""The shop's own plan and the plans it can choose from."""

from fastapi import APIRouter

from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.billing import service
from app.modules.billing.schemas import PlanOut, SubscriptionOut
from app.modules.business.service import get_business

router = APIRouter(prefix="/subscription", tags=["billing"])


@router.get("", response_model=SubscriptionOut)
async def my_subscription(user: CurrentUser, session: SessionDep) -> SubscriptionOut:
    """Plan, trial days left, and usage against the plan's limits. Works even when the trial ended."""
    return await service.subscription(session, await get_business(session, user))


@router.get("/plans", response_model=list[PlanOut])
async def plans(_: CurrentUser, session: SessionDep) -> list[PlanOut]:
    return [PlanOut.model_validate(p) for p in await service.public_plans(session)]
