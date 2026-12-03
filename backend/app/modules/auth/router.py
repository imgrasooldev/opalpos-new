from fastapi import APIRouter, Request, status

from app.modules.auth import service
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.schemas import (
    AdminView,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(data: RegisterRequest, session: SessionDep) -> TokenResponse:
    """Create a business, its main branch and the owner account, then log the owner in."""
    return await service.register(session, data)


@router.post("/login", response_model=TokenResponse)
async def login(data: LoginRequest, session: SessionDep) -> TokenResponse:
    return await service.login(session, data)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(data: RefreshRequest, session: SessionDep) -> TokenResponse:
    return await service.refresh(session, data.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshRequest, session: SessionDep) -> None:
    await service.logout(session, data.refresh_token)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser, request: Request) -> UserOut:
    out = UserOut.model_validate(user)
    view = getattr(request.state, "admin_view", None)
    out.admin_view = AdminView(**view) if view else None
    return out
