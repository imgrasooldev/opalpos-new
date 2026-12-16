"""The shop's own plan and the plans it can choose from."""

from fastapi import APIRouter

from app.core.errors import AppError
from app.modules.admin.models import AdminRole
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.billing import discounts, invoices, service
from app.modules.billing.schemas import PlanOut, ShopInvoice, SubscriptionOut
from app.modules.business.service import get_business
from app.modules.notifications.service import notify_admins
from app.modules.team.permissions import can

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
    """The shop's bills from OpalPOS (needs billing.view), newest first."""
    if not await can(session, user, "billing.view"):
        raise AppError(403, "forbidden", "You don't have permission to see the shop's bills.")
    return await invoices.shop_invoices(session, user.business_id)


async def _can_see_billing(session: SessionDep, user: CurrentUser) -> None:
    if not await can(session, user, "billing.view"):
        raise AppError(403, "forbidden", "You don't have permission to see the shop's bills.")


@router.get("/discount", response_model=discounts.ShopSavings)
async def my_discount(user: CurrentUser, session: SessionDep) -> discounts.ShopSavings:
    """The shop's promo code (if one is running) and its OpalPOS credit."""
    await _can_see_billing(session, user)
    return await discounts.shop_savings(session, user.business_id)


@router.post("/discount", response_model=discounts.ShopSavings)
async def redeem_code(
    data: discounts.ApplyCode, user: CurrentUser, session: SessionDep
) -> discounts.ShopSavings:
    """Enter a promo code. It is taken off the plan price on the next invoices."""
    await _can_see_billing(session, user)
    business = await get_business(session, user)
    discount = await discounts.apply_code(session, business, data.code, f"{user.name} (shop)")
    await notify_admins(
        session,
        (AdminRole.SuperAdmin, AdminRole.Billing),
        kind="billing",
        title=f"Promo code used: {discount.code}",
        body=f"{business.name} entered {discount.code}.",
        link=f"/admin/businesses/{business.id}",
    )
    await session.commit()
    return await discounts.shop_savings(session, business.id)
