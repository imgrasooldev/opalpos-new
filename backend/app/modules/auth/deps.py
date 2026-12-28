"""Dependencies for protected routes."""

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.admin_temp import ADMIN_TEMP_KEY
from app.core.config import get_settings
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.modules.admin.models import PlatformAdmin
from app.modules.auth.models import Role, User
from app.modules.billing.models import SubscriptionStatus
from app.modules.billing.service import is_blocked, refresh_status
from app.modules.business.models import Business
from app.modules.registers.models import Register

bearer = HTTPBearer(auto_error=False)

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_current_user(
    request: Request,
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
    if user is None or not user.is_active or int(str(payload.get("ver", 0))) != user.token_version:
        raise AppError(401, "invalid_token", "Please log in.")
    await ensure_business_active(session, user)
    # For error reports on the Monitoring page.
    request.state.business_id = user.business_id
    request.state.user_id = user.id
    request.state.admin_view = None
    request.state.via_user_id = uuid.UUID(str(payload["via"])) if "via" in payload else None
    request.state.device_hash = payload.get("dev")
    if "dev" in payload and await paired_register(session, user.business_id, str(payload["dev"])) is None:
        raise AppError(401, "device_unpaired", "This device is no longer a register. Set it up again.")
    if "dev" in payload or "via" in payload:
        from app.modules.team.permissions import PIN_SESSION_KEY

        session.info[PIN_SESSION_KEY] = True
    if "dev" in payload and user.role == Role.Owner:
        _limit_owner_on_register(request, session, user)
    if "imp" in payload:
        await _start_admin_view(request, session, payload)
    else:
        await _check_subscription(request, session, user)
    return user


# Still reachable when the trial ended, so the shop can see why, pick a plan and ask support.
OPEN_WHEN_BLOCKED = {
    "/api/v1/auth/me",
    "/api/v1/subscription",
    "/api/v1/subscription/plans",
    "/api/v1/notifications",
    "/api/v1/notifications/read-all",
    "/api/v1/business/export",
}


# What the owner may change after a PIN log-in on a register. Reading goes by their permissions there.
OWNER_ON_REGISTER_WRITES = tuple(
    f"/api/v1/{path}"
    for path in ("auth/", "register/", "sales/", "customers", "notifications/", "whats-new/", "nps")
)


def _limit_owner_on_register(request: Request, session: AsyncSession, user: User) -> None:
    """A 4-digit PIN opens the counter for the owner, not the shop: no staff, settings, billing or export."""
    from app.modules.team.permissions import OWNER_ON_REGISTER_KEY

    session.info[OWNER_ON_REGISTER_KEY] = user.id
    path = request.url.path
    if path == "/api/v1/business/export" or (
        request.method != "GET" and not path.startswith(OWNER_ON_REGISTER_WRITES)
    ):
        raise AppError(403, "own_login", "Log in with your password to do this.")


async def paired_register(session: AsyncSession, business_id: uuid.UUID, device_hash: str) -> Register | None:
    """The register a PIN log-in was made on, while that device is still paired as it."""
    register: Register | None = await session.scalar(
        select(Register).where(
            Register.device_token_hash == device_hash, Register.business_id == business_id, Register.is_active
        )
    )
    return register


async def _check_subscription(request: Request, session: AsyncSession, user: User) -> None:
    business = await session.get(Business, user.business_id)
    if business is None:
        return
    await refresh_status(session, business)
    path = request.url.path
    if path not in OPEN_WHEN_BLOCKED and not path.startswith("/api/v1/support/"):
        refuse_if_blocked(business)


def refuse_if_blocked(business: Business) -> None:
    if not is_blocked(business):
        return
    if business.approved_at is None:
        raise AppError(
            403, "pending_approval", "Your shop is waiting for approval. We'll email you when it opens."
        )
    if business.subscription_status == SubscriptionStatus.Expired:
        raise AppError(402, "trial_ended", "Your free trial has ended. Choose a plan to keep using OpalPOS.")
    if business.subscription_status == SubscriptionStatus.Unpaid:
        raise AppError(
            402,
            "subscription_unpaid",
            "Your OpalPOS bill is overdue, so the shop is paused. Pay it to start again.",
        )
    raise AppError(402, "subscription_ended", "Your OpalPOS plan has ended. Choose a plan to start again.")


async def _start_admin_view(request: Request, session: AsyncSession, payload: dict[str, object]) -> None:
    """A SaaS admin opened this shop as its owner: check the admin, and make new rows temporary.
    In setup mode the rows stay, so nothing may be rung up: a trial sale would be a real one."""
    try:
        admin = await session.get(PlatformAdmin, uuid.UUID(str(payload["imp"])))
    except ValueError as exc:
        raise AppError(401, "invalid_token", "Please log in.") from exc
    if admin is None or not admin.is_active or int(str(payload.get("aver", 0))) != admin.token_version:
        raise AppError(401, "invalid_token", "Please log in.")
    hours = get_settings().admin_temp_data_hours
    setup = payload.get("setup") is True
    if not setup:
        session.info[ADMIN_TEMP_KEY] = datetime.now(UTC) + timedelta(hours=hours)
    elif request.method != "GET" and request.url.path.startswith("/api/v1/register/"):
        raise AppError(
            403,
            "setup_mode",
            "You are setting this shop up, so sales, drawers and the time clock are off. "
            'To try the register, use "Open as owner".',
        )
    request.state.admin_view = {
        "admin_name": admin.name,
        "ends_at": datetime.fromtimestamp(int(str(payload["exp"])), UTC),
        "temp_data_hours": hours,
        "setup": setup,
    }


async def ensure_business_active(session: AsyncSession, user: User) -> None:
    ensure_active(await session.get(Business, user.business_id))


def ensure_active(business: Business | None) -> None:
    if business is None or not business.is_active:
        raise AppError(403, "business_suspended", "This business is suspended. Contact support.")


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[User], Awaitable[User]]:
    """Dependency: the current user must have one of these roles."""

    async def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise AppError(403, "forbidden", "You don't have permission to do this.")
        return user

    return check


OwnerUser = Annotated[User, Depends(require_roles(Role.Owner))]
ManagerUser = Annotated[User, Depends(require_roles(Role.Owner, Role.Manager))]
