"""SaaS admin sign-in and own account: lockout, two-step login (authenticator app), password."""

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pyotp
import segno
from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import throttle
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    check_password,
    create_admin_token,
    decode_admin_token,
    hash_password,
    hash_password_async,
    verify_password,
)
from app.modules.admin import security
from app.modules.admin.audit import audit
from app.modules.admin.models import AdminResetCode, PlatformAdmin
from app.modules.admin.schemas import AdminLoginResponse, TotpSetupOut

MFA_TICKET_MINUTES = 5
RECOVERY_CODE_COUNT = 8

WRONG_LOGIN = AppError(401, "invalid_credentials", "Wrong email or password.")
WRONG_CODE = AppError(401, "invalid_code", "That code is not right. Try the newest one from your app.")


def _now() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


async def _signed_in(
    session: AsyncSession, admin: PlatformAdmin, request: Request | None
) -> AdminLoginResponse:
    """A token for a new signed-in browser (AdminSession), so it can be listed and signed out."""
    admin.failed_logins = 0
    admin.locked_until = None
    admin.last_login_at = _now()
    browser = await security.start_session(session, admin, request)
    return AdminLoginResponse(
        access_token=create_admin_token(admin.id, admin.token_version, session_id=browser.id),
        expires_in=get_settings().admin_token_minutes * 60,
    )


async def login(
    session: AsyncSession, email: str, password: str, ip: str = "", request: Request | None = None
) -> AdminLoginResponse:
    # Counted before the password is checked: 5 wrong in a row lock this email for 15 minutes.
    # Unknown emails count the same way and get the same answer, so admins can't be discovered.
    email = email.strip().lower()
    await throttle.attempt(session, throttle.LOGIN_IP, ip)
    await throttle.attempt(session, throttle.ADMIN_LOGIN, email)
    admin = await session.scalar(select(PlatformAdmin).where(PlatformAdmin.email == email))
    active = admin is not None and admin.is_active
    valid, new_hash = await check_password(password, admin.password_hash if admin and active else None)
    if admin is None or not active or not valid:
        raise WRONG_LOGIN
    await throttle.clear(session, throttle.ADMIN_LOGIN, email)
    if new_hash:
        admin.password_hash = new_hash
    if admin.totp_enabled:
        # The 2-step code keeps its own count: a right password does not reset it.
        await session.commit()
        ticket = create_admin_token(
            admin.id, admin.token_version, kind="admin_mfa", minutes=MFA_TICKET_MINUTES
        )
        return AdminLoginResponse(mfa_required=True, mfa_token=ticket)
    response = await _signed_in(session, admin, request)
    audit(session, admin, "signed_in")
    await session.commit()
    return response


def admin_id_of_ticket(mfa_token: str) -> uuid.UUID | None:
    """Whose 2-step ticket this is (for the login history), even when it has expired."""
    try:
        payload = decode_admin_token(mfa_token, kind="admin_mfa", verify_exp=False)
        return uuid.UUID(payload["sub"])
    except jwt.InvalidTokenError, KeyError, ValueError:
        return None


async def login_with_code(
    session: AsyncSession, mfa_token: str, code: str, request: Request | None = None
) -> AdminLoginResponse:
    """Second step: a code from the authenticator app, or one of the recovery codes."""
    try:
        payload = decode_admin_token(mfa_token, kind="admin_mfa")
        admin = await session.get(PlatformAdmin, uuid.UUID(payload["sub"]))
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise AppError(401, "mfa_expired", "This sign-in took too long. Please start again.") from exc
    if (
        admin is None
        or not admin.is_active
        or payload.get("ver") != admin.token_version
        or not admin.totp_enabled
    ):
        raise AppError(401, "mfa_expired", "This sign-in took too long. Please start again.")
    await throttle.attempt(session, throttle.ADMIN_CODE, str(admin.id))
    if not (_check_totp(admin, code) or _use_recovery_code(admin, code)):
        raise WRONG_CODE
    await throttle.clear(session, throttle.ADMIN_CODE, str(admin.id))
    response = await _signed_in(session, admin, request)
    audit(session, admin, "signed_in", "with two-step code")
    await session.commit()
    return response


async def change_password(
    session: AsyncSession, admin: PlatformAdmin, current: str, new: str, request: Request | None = None
) -> AdminLoginResponse:
    if not verify_password(current, admin.password_hash)[0]:
        raise AppError(400, "wrong_password", "Your current password is not right.")
    if current == new:
        raise AppError(400, "same_password", "Choose a password you haven't used here.")
    admin.password_hash = hash_password(new)
    admin.token_version += 1  # other browsers are signed out; this one gets a fresh token
    await security.end_all_sessions(session, admin.id)
    response = await _signed_in(session, admin, request)
    audit(session, admin, "changed_own_password")
    await session.commit()
    return response


async def start_totp(session: AsyncSession, admin: PlatformAdmin) -> TotpSetupOut:
    if admin.totp_enabled:
        raise AppError(409, "already_enabled", "Two-step login is already on.")
    admin.totp_secret = pyotp.random_base32()
    await session.commit()
    uri = pyotp.TOTP(admin.totp_secret).provisioning_uri(name=admin.email, issuer_name="OpalPOS Admin")
    qr = segno.make(uri, error="m").svg_inline(scale=5, border=2, dark="#1d2144")
    return TotpSetupOut(secret=admin.totp_secret, otpauth_uri=uri, qr_svg=qr)


async def enable_totp(session: AsyncSession, admin: PlatformAdmin, code: str) -> list[str]:
    if admin.totp_enabled:
        raise AppError(409, "already_enabled", "Two-step login is already on.")
    if not admin.totp_secret or not _check_totp(admin, code):
        raise WRONG_CODE
    admin.totp_enabled = True
    codes = _new_recovery_codes(admin)
    await session.commit()
    return codes


async def disable_totp(session: AsyncSession, admin: PlatformAdmin, password: str, code: str) -> None:
    if not admin.totp_enabled:
        raise AppError(409, "not_enabled", "Two-step login is off.")
    if not verify_password(password, admin.password_hash)[0]:
        raise AppError(400, "wrong_password", "Your password is not right.")
    if not (_check_totp(admin, code) or _use_recovery_code(admin, code)):
        raise WRONG_CODE
    _clear_totp(admin)
    await session.commit()


async def regenerate_recovery_codes(session: AsyncSession, admin: PlatformAdmin, code: str) -> list[str]:
    if not admin.totp_enabled:
        raise AppError(409, "not_enabled", "Two-step login is off.")
    if not _check_totp(admin, code):
        raise WRONG_CODE
    codes = _new_recovery_codes(admin)
    await session.commit()
    return codes


def recovery_codes_left(admin: PlatformAdmin) -> int:
    return len([line for line in (admin.recovery_codes or "").splitlines() if line])


def _clear_totp(admin: PlatformAdmin) -> None:
    admin.totp_enabled = False
    admin.totp_secret = None
    admin.recovery_codes = None


def _check_totp(admin: PlatformAdmin, code: str) -> bool:
    code = code.strip().replace(" ", "")
    if not admin.totp_secret or not re.fullmatch(r"[0-9]{6}", code):
        return False
    return pyotp.TOTP(admin.totp_secret).verify(code, valid_window=1)


def _hash_recovery(code: str) -> str:
    return hashlib.sha256(code.strip().lower().replace("-", "").encode()).hexdigest()


def _use_recovery_code(admin: PlatformAdmin, code: str) -> bool:
    hashes = [line for line in (admin.recovery_codes or "").splitlines() if line]
    wanted = _hash_recovery(code)
    for stored in hashes:
        if hmac.compare_digest(stored, wanted):
            hashes.remove(stored)
            admin.recovery_codes = "\n".join(hashes)
            return True
    return False


def _new_recovery_codes(admin: PlatformAdmin) -> list[str]:
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    codes = []
    for _ in range(RECOVERY_CODE_COUNT):
        raw = "".join(secrets.choice(alphabet) for _ in range(8))
        codes.append(f"{raw[:4]}-{raw[4:]}")
    admin.recovery_codes = "\n".join(_hash_recovery(c) for c in codes)
    return codes


def reset_totp_by_super_admin(admin: PlatformAdmin) -> None:
    """For an admin who lost their phone and recovery codes."""
    _clear_totp(admin)
    admin.token_version += 1  # its open sessions no longer match the token version


async def start_password_reset(session: AsyncSession, email: str, ip: str = "") -> tuple[str, str] | None:
    """Forgot password: a 6-digit code for this admin's email. Returns (email, code) to send, or None.

    The caller always answers the same way, so nobody learns which emails are admins.
    """
    email = email.strip().lower()
    await throttle.attempt(session, throttle.FORGOT_IP, ip)
    await throttle.attempt(session, throttle.FORGOT, f"admin:{email}")
    admin = await session.scalar(select(PlatformAdmin).where(PlatformAdmin.email == email))
    if admin is None or not admin.is_active:
        return None
    now = _now()
    await session.execute(
        update(AdminResetCode)
        .where(AdminResetCode.admin_id == admin.id, AdminResetCode.used_at.is_(None))
        .values(used_at=now)  # only the newest code works
    )
    code = f"{secrets.randbelow(1_000_000):06d}"
    session.add(
        AdminResetCode(
            admin_id=admin.id,
            code_hash=_code_hash(code),
            expires_at=now + timedelta(minutes=get_settings().password_reset_minutes),
        )
    )
    await session.commit()
    return admin.email, code


async def reset_password(session: AsyncSession, email: str, code: str, password: str) -> None:
    """New password with the emailed code. Every browser is signed out; two-step login stays on."""
    wrong = AppError(400, "invalid_code", "This code is wrong or has expired. Ask for a new one.")
    admin = await session.scalar(select(PlatformAdmin).where(PlatformAdmin.email == email.strip().lower()))
    if admin is None or not admin.is_active:
        raise wrong
    await throttle.attempt(session, throttle.RESET_CODE, f"admin:{admin.id}")
    stored = await session.scalar(
        select(AdminResetCode)
        .where(AdminResetCode.admin_id == admin.id, AdminResetCode.used_at.is_(None))
        .order_by(AdminResetCode.created_at.desc())
        .limit(1)
    )
    now = _now()
    if (
        stored is None
        or _as_utc(stored.expires_at) <= now
        or not hmac.compare_digest(stored.code_hash, _code_hash(code))
    ):
        raise wrong
    stored.used_at = now
    admin.password_hash = await hash_password_async(password)
    admin.token_version += 1
    await security.end_all_sessions(session, admin.id)
    await throttle.clear(session, throttle.RESET_CODE, f"admin:{admin.id}")
    await throttle.clear(session, throttle.ADMIN_LOGIN, admin.email)
    audit(session, admin, "reset_own_password", "with an emailed code")
    await session.commit()


def _code_hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()
