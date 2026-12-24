"""Platform settings, feature flags and the audit log (SaaS admin), plus what shops and sign-up pages read."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status

from app.core.sorting import PageSizeParam, SortParam
from app.modules.admin.deps import CurrentAdmin, SuperAdmin
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.platform import service
from app.modules.platform.schemas import (
    AuditPage,
    FeatureFlagCreate,
    FeatureFlagOut,
    FeatureFlagUpdate,
    PlatformSettingsOut,
    PlatformSettingsUpdate,
    PlatformStatus,
    ShopFeatures,
    SignupPlans,
)

router = APIRouter(tags=["platform"])


@router.get("/platform/status", response_model=PlatformStatus)
async def platform_status(session: SessionDep) -> PlatformStatus:
    """Public: are sign-ups open, and the maintenance banner (if on)."""
    return await service.platform_status(session)


@router.get("/platform/plans", response_model=SignupPlans)
async def signup_plans(session: SessionDep) -> SignupPlans:
    """Public: the plans a new shop can choose, and how long the free trial is."""
    return await service.signup_plans(session)


@router.get("/features", response_model=ShopFeatures)
async def my_features(user: CurrentUser, session: SessionDep) -> ShopFeatures:
    """Feature flags that are on for the signed-in user's shop."""
    return ShopFeatures(features=await service.shop_features(session, user.business_id))


@router.get("/admin/settings", response_model=PlatformSettingsOut, tags=["saas admin"])
async def get_settings(_: CurrentAdmin, session: SessionDep) -> PlatformSettingsOut:
    return await service.get_platform_settings(session)


@router.patch("/admin/settings", response_model=PlatformSettingsOut, tags=["saas admin"])
async def update_settings(
    data: PlatformSettingsUpdate, admin: SuperAdmin, session: SessionDep
) -> PlatformSettingsOut:
    """Sign-ups on/off, trial length and plan, maintenance banner."""
    return await service.update_platform_settings(session, admin, data)


@router.get("/admin/feature-flags", response_model=list[FeatureFlagOut], tags=["saas admin"])
async def list_flags(_: CurrentAdmin, session: SessionDep) -> list[FeatureFlagOut]:
    return await service.list_flags(session)


@router.post(
    "/admin/feature-flags",
    response_model=FeatureFlagOut,
    status_code=status.HTTP_201_CREATED,
    tags=["saas admin"],
)
async def create_flag(data: FeatureFlagCreate, admin: SuperAdmin, session: SessionDep) -> FeatureFlagOut:
    return await service.create_flag(session, admin, data)


@router.patch("/admin/feature-flags/{flag_id}", response_model=FeatureFlagOut, tags=["saas admin"])
async def update_flag(
    flag_id: uuid.UUID, data: FeatureFlagUpdate, admin: SuperAdmin, session: SessionDep
) -> FeatureFlagOut:
    """Turn on for everyone, nobody, or only the selected shops."""
    return await service.update_flag(session, admin, flag_id, data)


@router.delete("/admin/feature-flags/{flag_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["saas admin"])
async def delete_flag(flag_id: uuid.UUID, admin: SuperAdmin, session: SessionDep) -> None:
    await service.delete_flag(session, admin, flag_id)


@router.get("/admin/audit-log", response_model=AuditPage, tags=["saas admin"])
async def audit_log(
    _: SuperAdmin,
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: PageSizeParam = 50,
    admin_id: uuid.UUID | None = None,
    action: Annotated[str | None, Query(max_length=40)] = None,
    business_id: uuid.UUID | None = None,
    scope: Literal["platform", "shops"] | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    since: datetime | None = None,
    until: datetime | None = None,
    sort: SortParam = None,
) -> AuditPage:
    """Everything every admin did, newest first."""
    return await service.audit_log(
        session,
        page=page,
        page_size=page_size,
        admin_id=admin_id,
        action=action,
        business_id=business_id,
        scope=scope,
        q=q,
        since=since,
        until=until,
        sort=sort,
    )
