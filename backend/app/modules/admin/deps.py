import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import AppError
from app.core.security import decode_admin_token
from app.modules.admin import security
from app.modules.admin.models import AdminRole, PlatformAdmin
from app.modules.auth.deps import SessionDep

bearer = HTTPBearer(auto_error=False)


async def get_current_admin(
    request: Request,
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> PlatformAdmin:
    if credentials is None:
        raise AppError(401, "not_authenticated", "Please log in.")
    try:
        payload = decode_admin_token(credentials.credentials)
        admin_id = uuid.UUID(payload["sub"])
    except jwt.ExpiredSignatureError as exc:
        raise AppError(401, "token_expired", "Session expired. Please log in again.") from exc
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise AppError(401, "invalid_token", "Please log in.") from exc
    admin = await session.get(PlatformAdmin, admin_id)
    if admin is None or not admin.is_active or payload.get("ver", 0) != admin.token_version:
        raise AppError(401, "invalid_token", "Please log in.")
    await security.check_address(session, request)
    if "sid" in payload:
        request.state.admin_session_id = (await security.check_session(session, admin.id, payload["sid"])).id
    request.state.admin_id = admin.id
    return admin


CurrentAdmin = Annotated[PlatformAdmin, Depends(get_current_admin)]


def require_admin_roles(*roles: AdminRole) -> Callable[[PlatformAdmin], Awaitable[PlatformAdmin]]:
    async def check(admin: CurrentAdmin) -> PlatformAdmin:
        if admin.role not in roles:
            raise AppError(403, "forbidden", "Your admin role can't do this.")
        return admin

    return check


SupportAdmin = Annotated[PlatformAdmin, Depends(require_admin_roles(AdminRole.SuperAdmin, AdminRole.Support))]
BillingAdmin = Annotated[PlatformAdmin, Depends(require_admin_roles(AdminRole.SuperAdmin, AdminRole.Billing))]
SuperAdmin = Annotated[PlatformAdmin, Depends(require_admin_roles(AdminRole.SuperAdmin))]
