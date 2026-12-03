import uuid
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import AppError
from app.core.security import decode_admin_token
from app.modules.admin.models import PlatformAdmin
from app.modules.auth.deps import SessionDep

bearer = HTTPBearer(auto_error=False)


async def get_current_admin(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> PlatformAdmin:
    if credentials is None:
        raise AppError(401, "not_authenticated", "Please log in.")
    try:
        admin_id = uuid.UUID(decode_admin_token(credentials.credentials)["sub"])
    except jwt.ExpiredSignatureError as exc:
        raise AppError(401, "token_expired", "Session expired. Please log in again.") from exc
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise AppError(401, "invalid_token", "Please log in.") from exc
    admin = await session.get(PlatformAdmin, admin_id)
    if admin is None or not admin.is_active:
        raise AppError(401, "invalid_token", "Please log in.")
    return admin


CurrentAdmin = Annotated[PlatformAdmin, Depends(get_current_admin)]
