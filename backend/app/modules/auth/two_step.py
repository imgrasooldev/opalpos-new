"""Two-step login for shop accounts that log in with a password (owners, managers, admins).

Turned on by each person on their own account (Your account). The owner can turn it off for a
staff member who lost their phone; a SaaS admin can do the same for the owner.
"""

import uuid
from datetime import UTC, datetime

import jwt
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import throttle, two_step
from app.core.errors import AppError
from app.core.security import create_admin_token, decode_admin_token, verify_password
from app.modules.auth.models import RefreshToken, User
from app.modules.auth.schemas import TwoStepNeeded, TwoStepSetup

TICKET_MINUTES = 5
TICKET_KIND = "shop_two_step"
EXPIRED = AppError(401, "two_step_expired", "This log-in took too long. Please start again.")
WRONG_CODE = AppError(401, "invalid_code", "That code is not right. Try the newest one from your app.")


def ticket_for(user: User) -> TwoStepNeeded:
    token = create_admin_token(user.id, user.token_version, kind=TICKET_KIND, minutes=TICKET_MINUTES)
    return TwoStepNeeded(two_step_token=token)


async def user_of_ticket(session: AsyncSession, token: str) -> User:
    try:
        payload = decode_admin_token(token, kind=TICKET_KIND)
        user = await session.get(User, uuid.UUID(payload["sub"]))
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise EXPIRED from exc
    if (
        user is None
        or not user.is_active
        or not user.totp_enabled
        or payload.get("ver") != user.token_version
    ):
        raise EXPIRED
    return user


async def check_login_code(session: AsyncSession, user: User, code: str) -> None:
    # Its own count: a right password does not reset it.
    await throttle.attempt(session, throttle.LOGIN_CODE, str(user.id))
    if not two_step.check_code_or_recovery(user, code):
        await session.commit()
        raise WRONG_CODE
    await throttle.clear(session, throttle.LOGIN_CODE, str(user.id))


async def start(session: AsyncSession, user: User) -> TwoStepSetup:
    if user.totp_enabled:
        raise AppError(409, "already_enabled", "Two-step login is already on.")
    secret, uri, qr = two_step.new_secret(user, user.email or user.username, "OpalPOS")
    await session.commit()
    return TwoStepSetup(secret=secret, otpauth_uri=uri, qr_svg=qr)


async def enable(session: AsyncSession, user: User, code: str) -> list[str]:
    if user.totp_enabled:
        raise AppError(409, "already_enabled", "Two-step login is already on.")
    await throttle.attempt(session, throttle.LOGIN_CODE, str(user.id))
    if not user.totp_secret or not two_step.check_code(user, code):
        await session.commit()
        raise WRONG_CODE
    await throttle.clear(session, throttle.LOGIN_CODE, str(user.id))
    user.totp_enabled = True
    codes = two_step.new_recovery_codes(user)
    await session.commit()
    return codes


async def disable(session: AsyncSession, user: User, password: str, code: str) -> None:
    if not user.totp_enabled:
        raise AppError(409, "not_enabled", "Two-step login is off.")
    if not verify_password(password, user.password_hash)[0]:
        raise AppError(400, "wrong_password", "Your password is not right.")
    await check_login_code(session, user, code)
    two_step.clear(user)
    await session.commit()


async def new_recovery_codes(session: AsyncSession, user: User, code: str) -> list[str]:
    if not user.totp_enabled:
        raise AppError(409, "not_enabled", "Two-step login is off.")
    await throttle.attempt(session, throttle.LOGIN_CODE, str(user.id))
    if not two_step.check_code(user, code):
        await session.commit()
        raise WRONG_CODE
    await throttle.clear(session, throttle.LOGIN_CODE, str(user.id))
    codes = two_step.new_recovery_codes(user)
    await session.commit()
    return codes


async def reset(session: AsyncSession, user: User) -> None:
    """Someone else turns it off (lost phone): they log in with the password, and every device
    they were signed in on is signed out."""
    if not user.totp_enabled:
        raise AppError(409, "not_enabled", "Two-step login is already off.")
    two_step.clear(user)
    user.token_version += 1
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
