import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.modules.admin import service
from app.modules.admin.deps import CurrentAdmin
from app.modules.admin.schemas import (
    AdminLoginRequest,
    AdminOut,
    AdminTokenResponse,
    BusinessPage,
    BusinessRow,
    BusinessUpdate,
    PlatformStats,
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


@router.patch("/businesses/{business_id}", response_model=BusinessRow)
async def update_business(
    business_id: uuid.UUID, data: BusinessUpdate, _: CurrentAdmin, session: SessionDep
) -> BusinessRow:
    """Suspend (is_active=false) or re-activate a business. Suspended users cannot log in."""
    return await service.set_business_active(session, business_id, data.is_active)
