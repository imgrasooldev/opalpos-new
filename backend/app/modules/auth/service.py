"""Register, login, refresh and logout."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.modules.auth.deps import ensure_business_active
from app.modules.auth.models import RefreshToken, Role, User
from app.modules.auth.schemas import LoginRequest, RegisterRequest, TokenResponse
from app.modules.business.models import Branch, Business

INVALID_LOGIN = AppError(401, "invalid_credentials", "Wrong username/email/phone or password.")


async def register(session: AsyncSession, data: RegisterRequest) -> TokenResponse:
    email = data.email.lower() if data.email else None
    if await session.scalar(select(User.id).where(User.username == data.username)):
        raise AppError(409, "username_taken", "This username is already taken.")
    matches = []
    if email:
        matches.append(User.email == email)
    if data.phone:
        matches.append(User.phone == data.phone)
    if await session.scalar(select(User.id).where(or_(*matches)).limit(1)):
        raise AppError(409, "account_exists", "An account with this email or phone already exists.")

    business = Business(name=data.business_name, email=email, phone=data.phone)
    session.add(business)
    await session.flush()
    session.add(Branch(business_id=business.id, name="Main branch"))
    user = User(
        business_id=business.id,
        username=data.username,
        name=data.owner_name,
        email=email,
        phone=data.phone,
        password_hash=hash_password(data.password),
        role=Role.Owner,
    )
    session.add(user)
    await session.flush()
    tokens = await _issue_tokens(session, user, data.device_name)
    await session.commit()
    return tokens


async def login(session: AsyncSession, data: LoginRequest) -> TokenResponse:
    login_value = data.login.strip()
    user = await session.scalar(
        select(User).where(
            or_(
                User.username == login_value.lower(),
                User.email == login_value.lower(),
                User.phone == login_value,
            )
        )
    )
    if user is None or not user.is_active:
        raise INVALID_LOGIN
    valid, new_hash = verify_password(data.password, user.password_hash)
    if not valid:
        raise INVALID_LOGIN
    await ensure_business_active(session, user)
    if new_hash:
        user.password_hash = new_hash
    user.last_login_at = datetime.now(UTC)
    tokens = await _issue_tokens(session, user, data.device_name)
    await session.commit()
    return tokens


async def refresh(session: AsyncSession, token: str) -> TokenResponse:
    stored = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(token))
    )
    if stored is None or stored.revoked_at is not None or _as_utc(stored.expires_at) <= datetime.now(UTC):
        raise AppError(401, "invalid_refresh_token", "Please log in again.")
    user = await session.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise AppError(401, "invalid_refresh_token", "Please log in again.")
    await ensure_business_active(session, user)
    stored.revoked_at = datetime.now(UTC)
    tokens = await _issue_tokens(session, user, stored.device_name)
    await session.commit()
    return tokens


async def logout(session: AsyncSession, token: str) -> None:
    stored = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(token))
    )
    if stored is not None and stored.revoked_at is None:
        stored.revoked_at = datetime.now(UTC)
        await session.commit()


async def _issue_tokens(session: AsyncSession, user: User, device_name: str | None) -> TokenResponse:
    settings = get_settings()
    refresh_token, token_hash = new_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            device_name=device_name,
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
        )
    )
    return TokenResponse(
        access_token=create_access_token(user.id, user.business_id, user.role.value),
        refresh_token=refresh_token,
        expires_in=settings.access_token_minutes * 60,
    )


def _as_utc(value: datetime) -> datetime:
    """SQLite drops the timezone; Postgres keeps it."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)
