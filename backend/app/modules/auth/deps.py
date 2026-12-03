"""Dependencies for protected routes."""

import uuid
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.modules.auth.models import User
from app.modules.business.models import Business

bearer = HTTPBearer(auto_error=False)

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_current_user(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials is None:
        raise AppError(401, "not_authenticated", "Please log in.")
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(payload["sub"])
    except jwt.ExpiredSignatureError as exc:
        raise AppError(401, "token_expired", "Session expired. Refresh the token.") from exc
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise AppError(401, "invalid_token", "Please log in.") from exc
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError(401, "invalid_token", "Please log in.")
    await ensure_business_active(session, user)
    return user


async def ensure_business_active(session: AsyncSession, user: User) -> None:
    business = await session.get(Business, user.business_id)
    if business is None or not business.is_active:
        raise AppError(403, "business_suspended", "This business is suspended. Contact support.")


CurrentUser = Annotated[User, Depends(get_current_user)]
