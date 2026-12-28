import uuid
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Header, Request, status

from app.core import two_step as totp
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.mailer import send_email
from app.core.throttle import client_ip
from app.modules.auth import logins, service, two_step
from app.modules.auth.deps import CurrentUser, SessionDep, paired_register
from app.modules.auth.models import Role, User
from app.modules.auth.schemas import (
    AdminView,
    ForgotPasswordRequest,
    LoginRequest,
    MessageOut,
    RecoveryCodes,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SetPasswordRequest,
    TokenResponse,
    TwoStepCode,
    TwoStepLogin,
    TwoStepNeeded,
    TwoStepOff,
    TwoStepSetup,
    UserOut,
)
from app.modules.billing import service as billing
from app.modules.business.models import Business
from app.modules.notifications import shop_emails
from app.modules.notifications.service import Outbox
from app.modules.registers import service as registers
from app.modules.registers.models import Register
from app.modules.team import service as team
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


@router.post("/login", response_model=TokenResponse | TwoStepNeeded)
async def login(data: LoginRequest, session: SessionDep, request: Request) -> TokenResponse | TwoStepNeeded:
    """5 wrong passwords in a row lock the account for 15 minutes (429). Every try is in the login history.

    With two-step login on, a right password returns two_step_required and a 5-minute
    two_step_token for POST /auth/login/code instead of tokens."""
    try:
        tokens = await service.login(session, data, client_ip(request))
    except AppError as error:
        await logins.record(request, login=data.login, method="password", success=False, reason=error.code)
        raise
    if isinstance(tokens, TokenResponse):
        await logins.record(request, login=data.login, method="password", success=True)
    return tokens


@router.post("/login/code", response_model=TokenResponse)
async def login_code(data: TwoStepLogin, session: SessionDep, request: Request) -> TokenResponse:
    """The second step: 6-digit code from the authenticator app, or a recovery code (each works once).
    5 wrong codes lock it for 15 minutes."""
    try:
        tokens, user = await service.login_with_code(session, data)
    except AppError as error:
        await logins.record(
            request, login="two-step code", method="two_step", success=False, reason=error.code
        )
        raise
    await logins.record(request, login=user.username, method="two_step", success=True, user=user)
    return tokens


async def _own_account(session: SessionDep, user: User, request: Request) -> User:
    """Only on your own password log-in: not after a PIN switch, nor a SaaS admin viewing the shop."""
    state = request.state
    if any(getattr(state, name, None) for name in ("via_user_id", "device_hash", "admin_view")):
        raise AppError(403, "own_login", "Log in with your own password to change this.")
    if await team.is_pin_only(session, user):
        raise AppError(403, "pin_only", "You log in with a PIN, so two-step login doesn't apply.")
    return user


@router.post("/two-step/setup", response_model=TwoStepSetup)
async def two_step_setup(user: CurrentUser, session: SessionDep, request: Request) -> TwoStepSetup:
    """A new secret and QR code for the authenticator app; it turns on after a good code."""
    return await two_step.start(session, await _own_account(session, user, request))


@router.post("/two-step/enable", response_model=RecoveryCodes)
async def two_step_enable(
    data: TwoStepCode, user: CurrentUser, session: SessionDep, request: Request
) -> RecoveryCodes:
    """The recovery codes are shown only this once."""
    me = await _own_account(session, user, request)
    return RecoveryCodes(codes=await two_step.enable(session, me, data.code))


@router.post("/two-step/disable", status_code=status.HTTP_204_NO_CONTENT)
async def two_step_disable(
    data: TwoStepOff, user: CurrentUser, session: SessionDep, request: Request
) -> None:
    me = await _own_account(session, user, request)
    await two_step.disable(session, me, data.password, data.code)


@router.post("/two-step/recovery-codes", response_model=RecoveryCodes)
async def two_step_new_codes(
    data: TwoStepCode, user: CurrentUser, session: SessionDep, request: Request
) -> RecoveryCodes:
    """New recovery codes; the old ones stop working."""
    me = await _own_account(session, user, request)
    return RecoveryCodes(codes=await two_step.new_recovery_codes(session, me, data.code))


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
        register = await _device_of(request, session, user)
        if register is not None:
            tokens, person = await service.device_pin(session, register, data.pin)
        else:
            tokens, person = await service.pin_switch(
                session, user, getattr(request.state, "via_user_id", None), data.pin, data.device_name
            )
    except AppError as error:
        await _wrong_pin(request, error, user.business_id)
        raise
    await logins.record(
        request, login=person.username or person.name, method="pin", success=True, user=person
    )
    return tokens


async def _device_of(request: Request, session: SessionDep, user: User) -> Register | None:
    device = getattr(request.state, "device_hash", None)
    return await paired_register(session, user.business_id, device) if device else None


async def _wrong_pin(request: Request, error: AppError, business_id: uuid.UUID) -> None:
    await logins.record(
        request,
        login="PIN",
        method="pin",
        success=False,
        reason="wrong_pin" if error.code == "invalid_pin" else error.code,
        business_id=business_id,
    )


@router.post("/device-pin", response_model=TokenResponse)
async def device_pin_login(
    data: PinLogin,
    request: Request,
    session: SessionDep,
    token: Annotated[str | None, Header(alias="X-Register-Token")] = None,
) -> TokenResponse:
    """Log in with a 4-digit PIN on a paired register; nobody has to log in with a password first.
    For everyone who works at the register's location. The owner gets the counter only: the rest of
    the shop needs their password."""
    register = await registers.register_of_device(session, token)
    try:
        tokens, person = await service.device_pin(session, register, data.pin)
    except AppError as error:
        await _wrong_pin(request, error, register.business_id)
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
    out.two_step = user.totp_enabled
    out.recovery_codes_left = totp.recovery_codes_left(user)
    out.password_login = not await team.is_pin_only(session, user)
    role = await session.get(BusinessRole, user.role_id) if user.role_id else None
    out.role_name = "Owner" if user.role == Role.Owner else (role.name if role else user.role.value.title())
    via_id = getattr(request.state, "via_user_id", None)
    via = await session.get(User, via_id) if via_id else None
    out.device_admin = via.name if via else None
    register = await _device_of(request, session, user)
    out.device_register = register.name if register else None
    business = await session.get(Business, user.business_id)
    out.subscription = await billing.brief(session, business) if business else None
    view = getattr(request.state, "admin_view", None)
    out.admin_view = AdminView(**view) if view else None
    return out
