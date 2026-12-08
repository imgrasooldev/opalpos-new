"""The shop's own plan and the plans it can choose from."""

from fastapi import APIRouter

from app.core.errors import AppError
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.models import Role
from app.modules.billing import invoices, service
from app.modules.billing.schemas import PlanOut, ShopInvoice, SubscriptionOut
from app.modules.business.service import get_business

router = APIRouter(prefix="/subscription", tags=["billing"])


@router.get("", response_model=SubscriptionOut)
async def my_subscription(user: CurrentUser, session: SessionDep) -> SubscriptionOut:
    """Plan, trial days left, and usage against the plan's limits. Works even when the trial ended."""
    return await service.subscription(session, await get_business(session, user))


@router.get("/plans", response_model=list[PlanOut])
async def plans(_: CurrentUser, session: SessionDep) -> list[PlanOut]:
    return [PlanOut.model_validate(p) for p in await service.public_plans(session)]


@router.get("/invoices", response_model=list[ShopInvoice])
async def my_invoices(user: CurrentUser, session: SessionDep) -> list[ShopInvoice]:
    """The shop's bills from OpalPOS (owners only), newest first."""
    if user.role != Role.Owner:
        raise AppError(403, "forbidden", "Only the owner can see invoices.")
    return await invoices.shop_invoices(session, user.business_id)
