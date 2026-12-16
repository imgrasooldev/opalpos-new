from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Request, status

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.mailer import send_email
from app.core.throttle import client_ip
from app.modules.auth import logins, service
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.models import Role, User
from app.modules.auth.schemas import (
    AdminView,
    ForgotPasswordRequest,
    LoginRequest,
    MessageOut,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SetPasswordRequest,
    TokenResponse,
    UserOut,
)
from app.modules.billing import service as billing
from app.modules.business.models import Business
from app.modules.notifications import shop_emails
from app.modules.notifications.service import Outbox
from app.modules.team.models import BusinessRole
from app.modules.team.permissions import permissions_of
from app.modules.team.schemas import PinLogin

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    data: RegisterRequest, session: SessionDep, request: Request, background: BackgroundTasks
) -> TokenResponse:
    """Create a business, its main branch and the owner account, then log the owner in.
    The owner gets a welcome email (username, how to log in, the store address)."""
    outbox = Outbox()
    tokens = await service.register(session, data, client_ip(request), outbox)
    background.add_task(outbox.send)
    return tokens


@router.post("/login", response_model=TokenResponse)
async def login(data: LoginRequest, session: SessionDep, request: Request) -> TokenResponse:
    """5 wrong passwords in a row lock the account for 15 minutes (429). Every try is in the login history."""
    try:
        tokens = await service.login(session, data, client_ip(request))
    except AppError as error:
        await logins.record(request, login=data.login, method="password", success=False, reason=error.code)
        raise
    await logins.record(request, login=data.login, method="password", success=True)
    return tokens


@router.post("/refresh", response_model=TokenResponse)
async def refresh(data: RefreshRequest, session: SessionDep) -> TokenResponse:
    return await service.refresh(session, data.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshRequest, session: SessionDep) -> None:
    await service.logout(session, data.refresh_token)


@router.post("/password/forgot", response_model=MessageOut)
async def forgot_password(
    data: ForgotPasswordRequest, session: SessionDep, background: BackgroundTasks, request: Request
) -> MessageOut:
    """Email a 6-digit code. Always the same answer, so it can't be used to find accounts."""
    found = await service.start_password_reset(session, data.login, client_ip(request))
    if found:
        email, code = found
        settings = get_settings()
        link = f"{settings.app_url}/reset-password?{urlencode({'login': data.login.strip(), 'code': code})}"
        subject, body = await shop_emails.reset_code(session, code, link, settings.password_reset_minutes)
        background.add_task(send_email, email, subject, body)
    return MessageOut(message="If this account has an email, we sent a code to it.")


@router.post("/password/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(data: ResetPasswordRequest, session: SessionDep) -> None:
    """Set a new password with the emailed code. Every device is signed out."""
    await service.reset_password(session, data.login, data.code, data.password)


@router.post("/password/set", status_code=status.HTTP_204_NO_CONTENT)
async def set_password(data: SetPasswordRequest, session: SessionDep) -> None:
    """Set a password with the one-time link from the invite email (shops a SaaS admin added)."""
    await service.set_password_with_link(session, data.token, data.password)


@router.post("/pin", response_model=TokenResponse)
async def pin_login(
    data: PinLogin, user: CurrentUser, request: Request, session: SessionDep
) -> TokenResponse:
    """Switch the person on this device with a 4-digit PIN. Needs the device's current session."""
    try:
        tokens, person = await service.pin_switch(
            session, user, getattr(request.state, "via_user_id", None), data.pin, data.device_name
        )
    except AppError as error:
        await logins.record(
            request,
            login="PIN",
            method="pin",
            success=False,
            reason="wrong_pin" if error.code == "invalid_pin" else error.code,
            business_id=user.business_id,
        )
        raise
    await logins.record(
        request, login=person.username or person.name, method="pin", success=True, user=person
    )
    return tokens


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser, request: Request, session: SessionDep) -> UserOut:
    out = UserOut.model_validate(user)
    out.permissions = await permissions_of(session, user)
    out.has_pin = user.pin_hash is not None
    role = await session.get(BusinessRole, user.role_id) if user.role_id else None
    out.role_name = "Owner" if user.role == Role.Owner else (role.name if role else user.role.value.title())
    via_id = getattr(request.state, "via_user_id", None)
    via = await session.get(User, via_id) if via_id else None
    out.device_admin = via.name if via else None
    business = await session.get(Business, user.business_id)
    out.subscription = await billing.brief(session, business) if business else None
    view = getattr(request.state, "admin_view", None)
    out.admin_view = AdminView(**view) if view else None
    return out
