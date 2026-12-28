"""Register, login, refresh, logout and password reset."""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import throttle
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.phones import phone_variants
from app.core.security import (
    check_password,
    create_access_token,
    hash_password_async,
    hash_refresh_token,
    new_refresh_token,
    next_refresh_token,
)
from app.modules.admin.models import AdminRole
from app.modules.auth import two_step
from app.modules.auth.deps import ensure_business_active, paired_register
from app.modules.auth.models import PasswordResetCode, RefreshToken, Role, User
from app.modules.auth.schemas import LoginRequest, RegisterRequest, TokenResponse, TwoStepLogin, TwoStepNeeded
from app.modules.billing.models import Plan
from app.modules.billing.service import chosen_plan, start_trial
from app.modules.business.models import Branch, Business
from app.modules.business.stores import check_new_slug, find_store, unique_slug
from app.modules.notifications import shop_emails
from app.modules.notifications.service import Outbox, notify_admins
from app.modules.platform.service import platform_status
from app.modules.registers.models import Register
from app.modules.team import service as team
from app.modules.team.permissions import default_roles

RESET_MAX_ATTEMPTS = 5
INVALID_CODE = AppError(400, "invalid_code", "This code is wrong or has expired. Ask for a new one.")

INVALID_LOGIN = AppError(401, "invalid_credentials", "Wrong username/email/phone or password.")


async def create_business_with_owner(
    session: AsyncSession,
    *,
    business_name: str,
    owner_name: str,
    username: str,
    email: str | None,
    phone: str | None,
    password: str,
    plan: Plan | None = None,
) -> tuple[Business, User]:
    """A new shop on a free trial, its main branch and its owner (not committed). Sign-up and SaaS admins use it."""
    email = email.lower() if email else None
    if await session.scalar(select(User.id).where(User.username == username)):
        raise AppError(409, "username_taken", "This username is already taken.")
    matches = []
    if email:
        matches.append(User.email == email)
    if phone:
        matches.append(User.phone == phone)
    if matches and await session.scalar(select(User.id).where(or_(*matches)).limit(1)):
        raise AppError(409, "account_exists", "An account with this email or phone already exists.")

    business = Business(
        name=business_name,
        slug=await unique_slug(session, business_name),
        email=email,
        phone=phone,
        approved_at=None if get_settings().new_shops_need_approval else datetime.now(UTC),
    )
    session.add(business)
    await start_trial(session, business, plan)
    await session.flush()
    session.add(Branch(business_id=business.id, name="Main branch"))
    session.add_all(default_roles(business.id))
    user = User(
        business_id=business.id,
        username=username,
        name=owner_name,
        email=email,
        phone=phone,
        password_hash=await hash_password_async(password),
        role=Role.Owner,
    )
    session.add(user)
    await session.flush()
    return business, user


async def register(
    session: AsyncSession, data: RegisterRequest, ip: str = "", outbox: Outbox | None = None
) -> TokenResponse:
    await throttle.attempt(session, throttle.SIGNUP_IP, ip)  # 10 new shops an hour per address
    if not (await platform_status(session)).signups_open:
        raise AppError(403, "signups_closed", "New sign-ups are paused right now. Please try again later.")
    plan = await chosen_plan(session, data.plan_id, public_only=True) if data.plan_id else None
    business, user = await create_business_with_owner(
        session,
        business_name=data.business_name,
        owner_name=data.owner_name,
        username=data.username,
        email=data.email,
        phone=data.phone,
        password=data.password,
        plan=plan,
    )
    if data.slug and data.slug.strip():
        business.slug = await check_new_slug(session, data.slug, business)
    from app.modules.referrals.service import on_signup

    referral = await on_signup(session, business, data.referral_code)
    extra = f" Plan: {plan.name}." if plan else ""
    if referral is not None:
        referrer = await session.get(Business, referral.referrer_id)
        extra += f" Referred by {referrer.name}." if referrer else ""
    await notify_admins(
        session,
        list(AdminRole),
        kind="new_shop",
        title=f"New shop: {business.name}",
        body=(
            f"{data.owner_name} signed up and is waiting for approval.{extra}"
            if business.approved_at is None
            else f"{data.owner_name} signed up and started a free trial.{extra}"
        ),
        link=f"/admin/businesses/{business.id}",
        email=True,
        outbox=outbox,
    )
    if user.email and outbox is not None:
        outbox.emails.append((user.email, *await shop_emails.welcome(session, user, business)))
    tokens = await _issue_tokens(session, user, data.device_name)
    await session.commit()
    return tokens


async def create_invite(session: AsyncSession, user: User) -> str:
    """A one-time "set your password" link token for a new owner (not committed). Only its hash is kept."""
    token = secrets.token_urlsafe(32)
    session.add(
        PasswordResetCode(
            user_id=user.id,
            code_hash=_hash_code(token),
            expires_at=datetime.now(UTC) + timedelta(days=get_settings().invite_days),
        )
    )
    return token


async def set_password_with_link(session: AsyncSession, token: str, password: str) -> None:
    """Use the emailed link once to set a password. Every other session ends."""
    now = datetime.now(UTC)
    stored = await session.scalar(
        select(PasswordResetCode).where(
            PasswordResetCode.code_hash == _hash_code(token), PasswordResetCode.used_at.is_(None)
        )
    )
    user = await session.get(User, stored.user_id) if stored else None
    if stored is None or user is None or not user.is_active or _as_utc(stored.expires_at) <= now:
        raise AppError(
            400,
            "invalid_link",
            'This link has expired or was already used. Use "Forgot password?" on the log-in page.',
        )
    stored.used_at = now
    user.password_hash = await hash_password_async(password)
    user.token_version += 1
    await session.commit()


async def find_by_login(session: AsyncSession, login: str) -> User | None:
    value = login.strip()
    return await session.scalar(
        select(User).where(
            or_(
                User.username == value.lower(),
                User.email == value.lower(),
                User.phone.in_(phone_variants(value)),
            )
        )
    )


async def login(session: AsyncSession, data: LoginRequest, ip: str = "") -> TokenResponse | TwoStepNeeded:
    # Counted before the password is checked: 5 wrong in a row lock this login name, and one
    # address trying many names is slowed down too. Unknown names count the same way.
    await throttle.attempt(session, throttle.LOGIN_IP, ip)
    await throttle.attempt(session, throttle.LOGIN, data.login)
    user = await find_by_login(session, data.login)
    active = user is not None and user.is_active
    valid, new_hash = await check_password(data.password, user.password_hash if user and active else None)
    if user is None or not active or not valid:
        raise INVALID_LOGIN
    await throttle.clear(session, throttle.LOGIN, data.login)
    await session.commit()
    if await team.is_pin_only(session, user):
        raise AppError(
            403, "pin_only", "You log in with your PIN on the shop's device, after an admin opens it."
        )
    if data.store:
        store = await find_store(session, data.store)
        if store is None or store.id != user.business_id:
            raise INVALID_LOGIN  # an account of another store: same answer as a wrong password
    await ensure_business_active(session, user)
    if new_hash:
        user.password_hash = new_hash
    if user.totp_enabled:
        await session.commit()
        return two_step.ticket_for(user)
    user.last_login_at = datetime.now(UTC)
    tokens = await _issue_tokens(session, user, data.device_name)
    await session.commit()
    return tokens


async def login_with_code(session: AsyncSession, data: TwoStepLogin) -> tuple[TokenResponse, User]:
    """Second step: a code from the authenticator app, or one of the recovery codes."""
    user = await two_step.user_of_ticket(session, data.two_step_token)
    await two_step.check_login_code(session, user, data.code)
    await ensure_business_active(session, user)
    user.last_login_at = datetime.now(UTC)
    tokens = await _issue_tokens(session, user, data.device_name)
    await session.commit()
    return tokens, user


async def refresh(session: AsyncSession, token: str) -> TokenResponse:
    """Replace the refresh token (rotation). Requests racing with the same token all get the one session
    that replaced it, for refresh_grace_seconds; after that, or once that session ended, it is refused."""
    stored = await _stored_token(session, token)
    if stored is None or _as_utc(stored.expires_at) <= datetime.now(UTC):
        raise AppError(401, "invalid_refresh_token", "Please log in again.")
    user = await session.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise AppError(401, "invalid_refresh_token", "Please log in again.")
    await ensure_business_active(session, user)
    via = await session.get(User, stored.via_user_id) if stored.via_user_id else None
    if stored.via_user_id and (via is None or not via.is_active):
        raise AppError(401, "invalid_refresh_token", "Please log in again.")
    device = stored.device_hash
    if device and await paired_register(session, user.business_id, device) is None:
        raise AppError(401, "invalid_refresh_token", "Please log in again.")
    if via is None and device is None and await team.is_pin_only(session, user):
        raise AppError(401, "invalid_refresh_token", "Please log in again.")
    successor = next_refresh_token(token)
    if await _revoke(session, token):
        tokens = await _issue_tokens(
            session, user, stored.device_name, via=via, refresh_token=successor, device_hash=device
        )
        await session.commit()
        return tokens
    # Already revoked: fine only if a refresh did it just now and the session it started is still open.
    # A log-out, a password reset or "sign out everywhere" leaves no open successor.
    replacement = await _stored_token(session, successor)
    if not await _just_revoked(session, token) or replacement is None or replacement.revoked_at is not None:
        raise AppError(401, "invalid_refresh_token", "Please log in again.")
    return _token_response(user, successor, via, device)


async def logout(session: AsyncSession, token: str) -> None:
    """End the session, also when a parallel request replaced its token a moment ago."""
    while not await _revoke(session, token) and await _just_revoked(session, token):
        token = next_refresh_token(token)
    await session.commit()


async def _stored_token(session: AsyncSession, token: str) -> RefreshToken | None:
    """Read from the database again, not from the session: another request may have changed it."""
    return await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(token))
        .execution_options(populate_existing=True)
    )


async def _revoke(session: AsyncSession, token: str) -> bool:
    """True for exactly one caller: the others wait for its commit and then match no row."""
    result = await session.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(token), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )
    return bool(result.rowcount)  # type: ignore[attr-defined]


async def _just_revoked(session: AsyncSession, token: str) -> bool:
    stored = await _stored_token(session, token)
    if stored is None or stored.revoked_at is None:
        return False
    grace = timedelta(seconds=get_settings().refresh_grace_seconds)
    return datetime.now(UTC) - _as_utc(stored.revoked_at) < grace


async def pin_switch(
    session: AsyncSession, current: User, via_id: uuid.UUID | None, pin: str, device_name: str | None
) -> tuple[TokenResponse, User]:
    """Switch the person on this device with a 4-digit PIN (see app.modules.team.service)."""
    person, admin = await team.pin_target(session, current, via_id, pin)
    await ensure_business_active(session, person)
    person.last_login_at = datetime.now(UTC)
    # Also when the admin comes back: 4 digits are not the password they opened the device with.
    tokens = await _issue_tokens(session, person, device_name, via=admin)
    await session.commit()
    return tokens, person


async def device_pin(session: AsyncSession, register: Register, pin: str) -> tuple[TokenResponse, User]:
    """Log in on a register with a PIN: the paired device itself is what a password log-in would be."""
    person = await team.device_pin_target(session, register, pin)
    await ensure_business_active(session, person)
    person.last_login_at = datetime.now(UTC)
    tokens = await _issue_tokens(session, person, register.name, device_hash=register.device_token_hash)
    await session.commit()
    return tokens, person


async def _issue_tokens(
    session: AsyncSession,
    user: User,
    device_name: str | None,
    *,
    via: User | None = None,
    refresh_token: str | None = None,
    device_hash: str | None = None,
) -> TokenResponse:
    refresh_token = refresh_token or new_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(refresh_token),
            device_name=device_name,
            via_user_id=via.id if via else None,
            device_hash=device_hash,
            expires_at=datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days),
        )
    )
    return _token_response(user, refresh_token, via, device_hash)


def _token_response(
    user: User, refresh_token: str, via: User | None, device_hash: str | None
) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(
            user.id,
            user.business_id,
            user.role.value,
            via_user_id=via.id if via else None,
            version=user.token_version,
            device_hash=device_hash,
        ),
        refresh_token=refresh_token,
        expires_in=get_settings().access_token_minutes * 60,
    )


def _as_utc(value: datetime) -> datetime:
    """SQLite drops the timezone; Postgres keeps it."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


async def start_password_reset(session: AsyncSession, login: str, ip: str = "") -> tuple[str, str] | None:
    """Create a reset code. Returns (email, code) to send, or None when there is nobody to email.

    The caller always answers the same way, so nobody can find out which accounts exist.
    At most 3 codes an hour per login name, and 10 an hour per address: no email bombing.
    """
    await throttle.attempt(session, throttle.FORGOT_IP, ip)
    await throttle.attempt(session, throttle.FORGOT, login)
    user = await find_by_login(session, login)
    if user is None or not user.is_active or not user.email:
        return None
    now = datetime.now(UTC)
    # Only the newest code works.
    await session.execute(
        update(PasswordResetCode)
        .where(PasswordResetCode.user_id == user.id, PasswordResetCode.used_at.is_(None))
        .values(used_at=now)
    )
    code = f"{secrets.randbelow(1_000_000):06d}"
    session.add(
        PasswordResetCode(
            user_id=user.id,
            code_hash=_hash_code(code),
            expires_at=now + timedelta(minutes=get_settings().password_reset_minutes),
        )
    )
    await session.commit()
    return user.email, code


async def reset_password(session: AsyncSession, login: str, code: str, password: str) -> None:
    user = await find_by_login(session, login)
    if user is None or not user.is_active:
        raise INVALID_CODE
    # 5 wrong codes an hour per account, counted before checking, across every code it was sent.
    await throttle.attempt(session, throttle.RESET_CODE, str(user.id))
    stored = await session.scalar(
        select(PasswordResetCode)
        .where(PasswordResetCode.user_id == user.id, PasswordResetCode.used_at.is_(None))
        .order_by(PasswordResetCode.created_at.desc())
    )
    now = datetime.now(UTC)
    if stored is None or _as_utc(stored.expires_at) <= now or stored.attempts >= RESET_MAX_ATTEMPTS:
        raise INVALID_CODE
    if not hmac.compare_digest(stored.code_hash, _hash_code(code)):
        raise INVALID_CODE
    stored.used_at = now
    user.password_hash = await hash_password_async(password)
    user.token_version += 1  # access tokens issued before this stop working
    await throttle.clear(session, throttle.RESET_CODE, str(user.id))
    await throttle.clear(session, throttle.LOGIN, login)
    # New password: sign out every device.
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await session.commit()


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()
