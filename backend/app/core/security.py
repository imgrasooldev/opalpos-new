"""Password hashing and tokens.

Passwords are hashed with argon2. Old bcrypt hashes (from the previous system) still verify,
and are re-hashed to argon2 on the next successful login.
"""

import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import anyio
import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import get_settings

password_hash = PasswordHash((Argon2Hasher(), BcryptHasher()))


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> tuple[bool, str | None]:
    """Return (is_valid, new_hash). new_hash is set when the stored hash should be upgraded."""
    # Laravel stores bcrypt as $2y$; the bcrypt library expects $2b$ (same algorithm).
    candidate = "$2b$" + hashed[4:] if hashed.startswith("$2y$") else hashed
    try:
        return password_hash.verify_and_update(password, candidate)
    except PwdlibError, ValueError:
        # e.g. a password over 72 bytes against an old bcrypt hash: simply wrong, never a 500.
        return False, None


_dummy_hash: str | None = None


async def check_password(password: str, hashed: str | None) -> tuple[bool, str | None]:
    """verify_password off the event loop (argon2 takes ~64 MB and tens of ms).

    With no account (hashed=None) it still hashes once, so a wrong name takes as long as a wrong
    password and nobody can tell which accounts exist by timing.
    """
    global _dummy_hash
    if hashed is None:
        if _dummy_hash is None:
            _dummy_hash = await anyio.to_thread.run_sync(hash_password, secrets.token_urlsafe(16))
        await anyio.to_thread.run_sync(verify_password, password, _dummy_hash)
        return False, None
    return await anyio.to_thread.run_sync(verify_password, password, hashed)


async def hash_password_async(password: str) -> str:
    return await anyio.to_thread.run_sync(hash_password, password)


def create_access_token(
    user_id: uuid.UUID,
    business_id: uuid.UUID,
    role: str,
    *,
    impersonator_id: uuid.UUID | None = None,
    via_user_id: uuid.UUID | None = None,
    minutes: int | None = None,
    version: int = 0,
    admin_version: int | None = None,
    setup: bool = False,
    device_hash: str | None = None,
) -> str:
    """Shop access token. impersonator_id marks a SaaS admin who opened the shop as this user;
    setup: to fill the shop for its owner, so what they add stays."""
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "bid": str(business_id),
        "role": role,
        "type": "access",
        "ver": version,  # the user's token_version: a reset or "sign out everyone" ends this token
        "iat": now,
        "exp": now + timedelta(minutes=minutes or settings.access_token_minutes),
    }
    if impersonator_id is not None:
        payload["imp"] = str(impersonator_id)
        payload["aver"] = admin_version or 0  # the admin's own sign-out / password change ends it too
        if setup:
            payload["setup"] = True
    if via_user_id is not None:
        payload["via"] = str(via_user_id)  # PIN switch on a device this user opened
    if device_hash is not None:
        payload["dev"] = device_hash  # PIN log-in on a register: ends when the device is unpaired
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    payload: dict[str, Any] = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Not an access token")
    return payload


def create_admin_token(
    admin_id: uuid.UUID,
    version: int = 0,
    *,
    kind: str = "admin",
    minutes: int | None = None,
    session_id: uuid.UUID | None = None,
) -> str:
    """Platform (SaaS) admin token. A different type, so it never works on shop routes.

    kind="admin_mfa" is the short ticket between the password step and the 2FA code step.
    """
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(admin_id),
        "type": kind,
        "ver": version,
        "iat": now,
        "exp": now + timedelta(minutes=minutes or settings.admin_token_minutes),
    }
    if session_id is not None:
        payload["sid"] = str(session_id)  # the admin's signed-in browser (AdminSession)
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_admin_token(token: str, kind: str = "admin", *, verify_exp: bool = True) -> dict[str, Any]:
    settings = get_settings()
    payload: dict[str, Any] = jwt.decode(
        token, settings.jwt_secret, algorithms=[settings.jwt_algorithm], options={"verify_exp": verify_exp}
    )
    if payload.get("type") != kind:
        raise jwt.InvalidTokenError("Wrong token type")
    return payload


def new_refresh_token() -> str:
    """For the client; only its hash_refresh_token is stored."""
    return secrets.token_urlsafe(48)


def next_refresh_token(token: str) -> str:
    """The token that replaces this one. Always the same for the same token, so parallel refreshes
    (also on different API processes) agree on it, though only hashes are stored. Needs the server's secret."""
    key = get_settings().jwt_secret.encode()
    digest = hmac.new(key, b"next-refresh-token:" + token.encode(), hashlib.sha512).digest()
    return base64.urlsafe_b64encode(digest[:48]).decode()


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
