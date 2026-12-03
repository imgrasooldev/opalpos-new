"""Platform admin: login, platform numbers, and managing businesses."""

import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import create_admin_token, hash_password, verify_password
from app.modules.admin.models import PlatformAdmin
from app.modules.admin.schemas import (
    AdminLoginRequest,
    AdminTokenResponse,
    BusinessPage,
    BusinessRow,
    DayCount,
    PlatformStats,
)
from app.modules.auth.models import Role, User
from app.modules.business.models import Branch, Business


async def login(session: AsyncSession, data: AdminLoginRequest) -> AdminTokenResponse:
    admin = await session.scalar(select(PlatformAdmin).where(PlatformAdmin.email == data.email.lower()))
    if admin is None or not admin.is_active:
        raise AppError(401, "invalid_credentials", "Wrong email or password.")
    valid, new_hash = verify_password(data.password, admin.password_hash)
    if not valid:
        raise AppError(401, "invalid_credentials", "Wrong email or password.")
    if new_hash:
        admin.password_hash = new_hash
    admin.last_login_at = datetime.now(UTC)
    await session.commit()
    return AdminTokenResponse(
        access_token=create_admin_token(admin.id),
        expires_in=get_settings().admin_token_minutes * 60,
    )


async def create_admin(session: AsyncSession, name: str, email: str, password: str) -> PlatformAdmin:
    email = email.strip().lower()
    if await session.scalar(select(PlatformAdmin.id).where(PlatformAdmin.email == email)):
        raise AppError(409, "admin_exists", "An admin with this email already exists.")
    admin = PlatformAdmin(name=name, email=email, password_hash=hash_password(password))
    session.add(admin)
    await session.commit()
    return admin


async def stats(session: AsyncSession) -> PlatformStats:
    now = datetime.now(UTC)
    total = await session.scalar(select(func.count(Business.id))) or 0
    active = await session.scalar(select(func.count(Business.id)).where(Business.is_active)) or 0
    users = await session.scalar(select(func.count(User.id))) or 0
    new_7d = await session.scalar(
        select(func.count(Business.id)).where(Business.created_at >= now - timedelta(days=7))
    )
    new_30d = await session.scalar(
        select(func.count(Business.id)).where(Business.created_at >= now - timedelta(days=30))
    )

    start = (now - timedelta(days=13)).date()
    recent = await session.scalars(
        select(Business.created_at).where(Business.created_at >= datetime.combine(start, datetime.min.time()))
    )
    per_day = Counter(created.date() for created in recent)
    days = [start + timedelta(days=offset) for offset in range(14)]

    return PlatformStats(
        businesses_total=total,
        businesses_active=active,
        businesses_suspended=total - active,
        users_total=users,
        new_businesses_7d=new_7d or 0,
        new_businesses_30d=new_30d or 0,
        signups_last_14_days=[DayCount(day=day, count=per_day.get(day, 0)) for day in days],
    )


async def list_businesses(
    session: AsyncSession, search: str | None, status: str | None, page: int, page_size: int
) -> BusinessPage:
    query = select(Business)
    if search:
        term = f"%{search.strip().lower()}%"
        owners = select(User.business_id).where(
            or_(func.lower(User.username).like(term), func.lower(User.name).like(term))
        )
        query = query.where(
            or_(
                func.lower(Business.name).like(term),
                func.lower(Business.email).like(term),
                Business.phone.like(term),
                Business.id.in_(owners),
            )
        )
    if status == "active":
        query = query.where(Business.is_active)
    elif status == "suspended":
        query = query.where(Business.is_active.is_(False))

    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    businesses = (
        await session.scalars(
            query.order_by(Business.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    return BusinessPage(
        items=await _rows(session, list(businesses)), total=total, page=page, page_size=page_size
    )


async def set_business_active(session: AsyncSession, business_id: uuid.UUID, is_active: bool) -> BusinessRow:
    business = await session.get(Business, business_id)
    if business is None:
        raise AppError(404, "not_found", "Business not found.")
    business.is_active = is_active
    await session.commit()
    return (await _rows(session, [business]))[0]


async def _rows(session: AsyncSession, businesses: list[Business]) -> list[BusinessRow]:
    ids = [b.id for b in businesses]
    if not ids:
        return []
    users = {
        business_id: count
        for business_id, count in await session.execute(
            select(User.business_id, func.count(User.id))
            .where(User.business_id.in_(ids))
            .group_by(User.business_id)
        )
    }
    branches = {
        business_id: count
        for business_id, count in await session.execute(
            select(Branch.business_id, func.count(Branch.id))
            .where(Branch.business_id.in_(ids))
            .group_by(Branch.business_id)
        )
    }
    owners = {
        owner.business_id: owner
        for owner in await session.scalars(
            select(User).where(User.business_id.in_(ids), User.role == Role.Owner)
        )
    }
    return [
        BusinessRow(
            id=b.id,
            name=b.name,
            email=b.email,
            phone=b.phone,
            owner_name=owners[b.id].name if b.id in owners else None,
            owner_username=owners[b.id].username if b.id in owners else None,
            users_count=users.get(b.id, 0),
            branches_count=branches.get(b.id, 0),
            is_active=b.is_active,
            created_at=b.created_at,
        )
        for b in businesses
    ]
