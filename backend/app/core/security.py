"""Password hashing and tokens.

Passwords are hashed with argon2. Old bcrypt hashes (from the previous system) still verify,
and are re-hashed to argon2 on the next successful login.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash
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
    return password_hash.verify_and_update(password, candidate)


def create_access_token(
    user_id: uuid.UUID,
    business_id: uuid.UUID,
    role: str,
    *,
    impersonator_id: uuid.UUID | None = None,
    via_user_id: uuid.UUID | None = None,
    minutes: int | None = None,
) -> str:
    """Shop access token. impersonator_id marks a SaaS admin who opened the shop as this user."""
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "bid": str(business_id),
        "role": role,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=minutes or settings.access_token_minutes),
    }
    if impersonator_id is not None:
        payload["imp"] = str(impersonator_id)
    if via_user_id is not None:
        payload["via"] = str(via_user_id)  # PIN switch on a device this user opened
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    payload: dict[str, Any] = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Not an access token")
    return payload


def create_admin_token(
    admin_id: uuid.UUID, version: int = 0, *, kind: str = "admin", minutes: int | None = None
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
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_admin_token(token: str, kind: str = "admin") -> dict[str, Any]:
    settings = get_settings()
    payload: dict[str, Any] = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    if payload.get("type") != kind:
        raise jwt.InvalidTokenError("Wrong token type")
    return payload


def new_refresh_token() -> tuple[str, str]:
    """Return (token for the client, sha256 hash to store)."""
    token = secrets.token_urlsafe(48)
    return token, hash_refresh_token(token)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
