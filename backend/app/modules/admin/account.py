"""SaaS admin sign-in and own account: lockout, two-step login (authenticator app), password."""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pyotp
import segno
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import create_admin_token, decode_admin_token, hash_password, verify_password
from app.modules.admin.audit import audit
from app.modules.admin.models import PlatformAdmin
from app.modules.admin.schemas import AdminLoginResponse, TotpSetupOut

MAX_FAILED = 5
LOCK_MINUTES = 15
MFA_TICKET_MINUTES = 5
RECOVERY_CODE_COUNT = 8

WRONG_LOGIN = AppError(401, "invalid_credentials", "Wrong email or password.")
WRONG_CODE = AppError(401, "invalid_code", "That code is not right. Try the newest one from your app.")


def _now() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _check_lock(admin: PlatformAdmin) -> None:
    if admin.locked_until and _as_utc(admin.locked_until) > _now():
        minutes = max(1, round((_as_utc(admin.locked_until) - _now()).total_seconds() / 60))
        raise AppError(429, "locked", f"Too many wrong tries. Try again in {minutes} min.")


async def _fail(session: AsyncSession, admin: PlatformAdmin, error: AppError) -> AppError:
    admin.failed_logins += 1
    if admin.failed_logins >= MAX_FAILED:
        admin.failed_logins = 0
        admin.locked_until = _now() + timedelta(minutes=LOCK_MINUTES)
    await session.commit()
    return error


def _signed_in(admin: PlatformAdmin) -> AdminLoginResponse:
    admin.failed_logins = 0
    admin.locked_until = None
    admin.last_login_at = _now()
    return AdminLoginResponse(
        access_token=create_admin_token(admin.id, admin.token_version),
        expires_in=get_settings().admin_token_minutes * 60,
    )


async def login(session: AsyncSession, email: str, password: str) -> AdminLoginResponse:
    admin = await session.scalar(select(PlatformAdmin).where(PlatformAdmin.email == email.strip().lower()))
    if admin is None or not admin.is_active:
        raise WRONG_LOGIN
    _check_lock(admin)
    valid, new_hash = verify_password(password, admin.password_hash)
    if not valid:
        raise await _fail(session, admin, WRONG_LOGIN)
    if new_hash:
        admin.password_hash = new_hash
    if admin.totp_enabled:
        admin.failed_logins = 0
        await session.commit()
        ticket = create_admin_token(
            admin.id, admin.token_version, kind="admin_mfa", minutes=MFA_TICKET_MINUTES
        )
        return AdminLoginResponse(mfa_required=True, mfa_token=ticket)
    response = _signed_in(admin)
    audit(session, admin, "signed_in")
    await session.commit()
    return response


async def login_with_code(session: AsyncSession, mfa_token: str, code: str) -> AdminLoginResponse:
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
    _check_lock(admin)
    if not (_check_totp(admin, code) or _use_recovery_code(admin, code)):
        raise await _fail(session, admin, WRONG_CODE)
    response = _signed_in(admin)
    audit(session, admin, "signed_in", "with two-step code")
    await session.commit()
    return response


async def change_password(
    session: AsyncSession, admin: PlatformAdmin, current: str, new: str
) -> AdminLoginResponse:
    if not verify_password(current, admin.password_hash)[0]:
        raise AppError(400, "wrong_password", "Your current password is not right.")
    if current == new:
        raise AppError(400, "same_password", "Choose a password you haven't used here.")
    admin.password_hash = hash_password(new)
    admin.token_version += 1  # other browsers are signed out; this one gets a fresh token
    response = _signed_in(admin)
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
    if not admin.totp_secret or not code.isdigit() or len(code) != 6:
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
    admin.token_version += 1
