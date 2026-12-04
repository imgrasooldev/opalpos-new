from fastapi import APIRouter, BackgroundTasks, Request, status

from app.core.config import get_settings
from app.core.mailer import send_email
from app.modules.auth import service
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.schemas import (
    AdminView,
    ForgotPasswordRequest,
    LoginRequest,
    MessageOut,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
)
from app.modules.billing import service as billing
from app.modules.business.models import Business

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


@router.post("/password/forgot", response_model=MessageOut)
async def forgot_password(
    data: ForgotPasswordRequest, session: SessionDep, background: BackgroundTasks
) -> MessageOut:
    """Email a 6-digit code. Always the same answer, so it can't be used to find accounts."""
    found = await service.start_password_reset(session, data.login)
    if found:
        email, code = found
        minutes = get_settings().password_reset_minutes
        background.add_task(
            send_email,
            email,
            f"Your OpalPOS code: {code}",
            f"Your OpalPOS password reset code is {code}.\n\n"
            f"It works for {minutes} minutes. If you didn't ask for it, you can ignore this email.",
        )
    return MessageOut(message="If this account has an email, we sent a code to it.")


@router.post("/password/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(data: ResetPasswordRequest, session: SessionDep) -> None:
    """Set a new password with the emailed code. Every device is signed out."""
    await service.reset_password(session, data.login, data.code, data.password)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser, request: Request, session: SessionDep) -> UserOut:
    out = UserOut.model_validate(user)
    business = await session.get(Business, user.business_id)
    out.subscription = await billing.brief(session, business) if business else None
    view = getattr(request.state, "admin_view", None)
    out.admin_view = AdminView(**view) if view else None
    return out
