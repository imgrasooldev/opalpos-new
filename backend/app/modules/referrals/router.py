"""Refer a shop (shop owners) and Admin → Referrals."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response, status

from app.core.errors import AppError
from app.modules.admin.deps import BillingAdmin, CurrentAdmin
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.models import Role
from app.modules.referrals import service

router = APIRouter(tags=["referrals"])


@router.get("/referrals", response_model=service.ShopReferrals)
async def my_referrals(user: CurrentUser, session: SessionDep) -> service.ShopReferrals:
    """The shop's link, and the shops that joined with it. Owners only."""
    if user.role != Role.Owner:
        raise AppError(403, "forbidden", "Only the shop owner can see referrals.")
    return await service.shop_page(session, user.business_id)


@router.get("/admin/referrals", response_model=service.ReferralsPage)
async def admin_referrals(
    _: CurrentAdmin,
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=1000)] = 25,
    show: Literal["all", "signed_up", "rewarded", "rejected"] = "all",
) -> service.ReferralsPage:
    return await service.admin_page(session, page=page, page_size=page_size, show=show)


@router.put("/admin/referrals/settings", response_model=service.ReferralSettings)
async def referral_settings(
    data: service.ReferralSettings, admin: BillingAdmin, session: SessionDep
) -> service.ReferralSettings:
    return await service.save_settings(session, admin, data)


@router.post("/admin/referrals/{referral_id}", status_code=status.HTTP_204_NO_CONTENT)
async def referral_decide(
    referral_id: uuid.UUID, data: service.Decision, admin: BillingAdmin, session: SessionDep
) -> Response:
    """Give the reward now (before the first payment) or reject the referral."""
    await service.decide(session, admin, referral_id, data)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
