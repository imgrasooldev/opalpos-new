"""The SaaS admin team (super admins only)."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import hash_password
from app.core.sorting import apply_sort, page_of, search_filter
from app.modules.admin.account import reset_totp_by_super_admin
from app.modules.admin.audit import audit
from app.modules.admin.models import AdminRole, PlatformAdmin
from app.modules.admin.schemas import AdminCreate, AdminMemberUpdate

ROLE_LABELS: dict[str, str] = {
    AdminRole.SuperAdmin: "Super admin",
    AdminRole.Support: "Support",
    AdminRole.Billing: "Billing",
}


async def list_admins(
    session: AsyncSession,
    *,
    q: str | None = None,
    sort: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[PlatformAdmin], int]:
    query = select(PlatformAdmin)
    if (match := search_filter(q, PlatformAdmin.name, PlatformAdmin.email)) is not None:
        query = query.where(match)
    query = apply_sort(
        query,
        sort,
        {
            "name": func.lower(PlatformAdmin.name),
            "email": PlatformAdmin.email,
            "role": PlatformAdmin.role,
            "status": PlatformAdmin.is_active,
            "last_login": PlatformAdmin.last_login_at,
            "added": PlatformAdmin.created_at,
        },
        "added",
        PlatformAdmin.id,
    )
    return await page_of(session, query, page, page_size)


async def add_admin(session: AsyncSession, me: PlatformAdmin, data: AdminCreate) -> PlatformAdmin:
    email = data.email.strip().lower()
    if await session.scalar(select(PlatformAdmin.id).where(PlatformAdmin.email == email)):
        raise AppError(409, "admin_exists", "An admin with this email already exists.")
    admin = PlatformAdmin(
        name=data.name.strip(), email=email, role=data.role, password_hash=hash_password(data.password)
    )
    session.add(admin)
    audit(session, me, "added_admin", f"{admin.name} ({admin.email}), {ROLE_LABELS[admin.role]}")
    await session.commit()
    return admin


async def update_admin(
    session: AsyncSession, me: PlatformAdmin, admin_id: uuid.UUID, data: AdminMemberUpdate
) -> PlatformAdmin:
    admin = await _get(session, admin_id)
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    if admin.id == me.id and ("role" in changes or changes.get("is_active") is False):
        raise AppError(409, "self_change", "You can't change your own role or turn yourself off.")
    if admin.id == me.id and "password" in changes:
        raise AppError(409, "self_change", "Change your own password under My account.")
    if "email" in changes:
        changes["email"] = changes["email"].strip().lower()
        if changes["email"] == admin.email:
            del changes["email"]
        elif await session.scalar(select(PlatformAdmin.id).where(PlatformAdmin.email == changes["email"])):
            raise AppError(409, "admin_exists", "An admin with this email already exists.")
    losing_super = (
        admin.role == AdminRole.SuperAdmin
        and admin.is_active
        and (
            changes.get("role", AdminRole.SuperAdmin) != AdminRole.SuperAdmin
            or changes.get("is_active") is False
        )
    )
    if losing_super and await _active_super_admins(session) <= 1:
        raise AppError(409, "last_super_admin", "There must always be one active super admin.")
    if (
        changes.get("is_active") is False
        or ("role" in changes and changes["role"] != admin.role)
        or "password" in changes
        or "email" in changes
    ):
        admin.token_version += 1  # signs them out so the change applies now
    notes = []
    for key in ("name", "email", "role", "is_active"):
        if key in changes and changes[key] != getattr(admin, key):
            if key == "role":
                notes.append(f"role {ROLE_LABELS[changes[key]]}")
            elif key == "is_active":
                notes.append("turned on" if changes[key] else "turned off")
            else:
                notes.append(f"{key} {changes[key]}")
    if "password" in changes:
        notes.append("new password")
        admin.password_hash = hash_password(changes.pop("password"))
        admin.failed_logins = 0
        admin.locked_until = None
    for key, value in changes.items():
        setattr(admin, key, value.strip() if isinstance(value, str) and key == "name" else value)
    if notes:
        audit(session, me, "changed_admin", f"{admin.name}: " + "; ".join(notes))
    await session.commit()
    return admin


async def reset_admin_2fa(session: AsyncSession, me: PlatformAdmin, admin_id: uuid.UUID) -> PlatformAdmin:
    admin = await _get(session, admin_id)
    if admin.id == me.id:
        raise AppError(409, "self_change", "Use My account to change your own two-step login.")
    reset_totp_by_super_admin(admin)
    audit(session, me, "reset_admin_2fa", admin.name)
    await session.commit()
    return admin


async def _get(session: AsyncSession, admin_id: uuid.UUID) -> PlatformAdmin:
    admin = await session.get(PlatformAdmin, admin_id)
    if admin is None:
        raise AppError(404, "not_found", "Admin not found.")
    return admin


async def _active_super_admins(session: AsyncSession) -> int:
    return (
        await session.scalar(
            select(func.count(PlatformAdmin.id)).where(
                PlatformAdmin.role == AdminRole.SuperAdmin, PlatformAdmin.is_active
            )
        )
        or 0
    )
