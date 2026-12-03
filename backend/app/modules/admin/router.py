import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status

from app.modules.admin import service
from app.modules.admin.deps import CurrentAdmin
from app.modules.admin.schemas import (
    ActionOut,
    AdminLoginRequest,
    AdminOut,
    AdminTokenResponse,
    BusinessDetail,
    BusinessPage,
    BusinessRow,
    BusinessUpdate,
    OwnerSession,
    OwnerUpdate,
    PasswordReset,
    PlatformStats,
    SignedOut,
)
from app.modules.auth.deps import SessionDep

router = APIRouter(prefix="/admin", tags=["saas admin"])


@router.post("/auth/login", response_model=AdminTokenResponse)
async def login(data: AdminLoginRequest, session: SessionDep) -> AdminTokenResponse:
    return await service.login(session, data)


@router.get("/auth/me", response_model=AdminOut)
async def me(admin: CurrentAdmin) -> AdminOut:
    return AdminOut.model_validate(admin)


@router.get("/stats", response_model=PlatformStats)
async def stats(_: CurrentAdmin, session: SessionDep) -> PlatformStats:
    return await service.stats(session)


@router.get("/businesses", response_model=BusinessPage)
async def businesses(
    _: CurrentAdmin,
    session: SessionDep,
    search: Annotated[str | None, Query(max_length=100)] = None,
    status: Literal["active", "suspended"] | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> BusinessPage:
    return await service.list_businesses(session, search, status, page, page_size)


@router.get("/businesses/{business_id}", response_model=BusinessDetail)
async def business_detail(business_id: uuid.UUID, _: CurrentAdmin, session: SessionDep) -> BusinessDetail:
    return await service.business_detail(session, business_id)


@router.patch("/businesses/{business_id}", response_model=BusinessRow)
async def update_business(
    business_id: uuid.UUID, data: BusinessUpdate, admin: CurrentAdmin, session: SessionDep
) -> BusinessRow:
    """Edit details, or suspend (is_active=false) / re-activate. Suspended users cannot log in."""
    return await service.update_business(session, admin, business_id, data)


@router.delete("/businesses/{business_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_business(business_id: uuid.UUID, admin: CurrentAdmin, session: SessionDep) -> None:
    await service.delete_business(session, admin, business_id)


@router.patch("/businesses/{business_id}/owner", response_model=BusinessDetail)
async def update_owner(
    business_id: uuid.UUID, data: OwnerUpdate, admin: CurrentAdmin, session: SessionDep
) -> BusinessDetail:
    return await service.update_owner(session, admin, business_id, data)


@router.post("/businesses/{business_id}/owner/password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_owner_password(
    business_id: uuid.UUID, data: PasswordReset, admin: CurrentAdmin, session: SessionDep
) -> None:
    """Set a new owner password; the owner is signed out everywhere."""
    await service.reset_owner_password(session, admin, business_id, data.password)


@router.post("/businesses/{business_id}/sign-out", response_model=SignedOut)
async def sign_out_everyone(business_id: uuid.UUID, admin: CurrentAdmin, session: SessionDep) -> SignedOut:
    return SignedOut(sessions=await service.sign_out_everyone(session, admin, business_id))


@router.post("/businesses/{business_id}/open-as-owner", response_model=OwnerSession)
async def open_as_owner(business_id: uuid.UUID, admin: CurrentAdmin, session: SessionDep) -> OwnerSession:
    """Short shop session as the owner. Rows created in it are deleted after admin_temp_data_hours."""
    return await service.open_as_owner(session, admin, business_id)


@router.get("/businesses/{business_id}/activity", response_model=list[ActionOut])
async def business_activity(business_id: uuid.UUID, _: CurrentAdmin, session: SessionDep) -> list[ActionOut]:
    return await service.business_activity(session, business_id)
