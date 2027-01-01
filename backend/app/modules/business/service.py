"""A shop's own business profile and its branches. Every query is limited to the user's business."""

import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.billing.service import check_limit
from app.modules.business.models import Branch, Business
from app.modules.business.schemas import BranchCreate, BranchUpdate, BusinessUpdate
from app.modules.catalog.models import PriceList

REQUIRED_BUSINESS_FIELDS = (
    "name",
    "timezone",
    "date_format",
    "time_format",
    "fiscal_year_start",
    "week_start",
)


def _clean(value: object) -> object:
    return (value.strip() or None) if isinstance(value, str) else value


async def get_business(session: AsyncSession, user: User) -> Business:
    business = await session.get(Business, user.business_id)
    if business is None:
        raise AppError(404, "not_found", "Business not found.")
    return business


async def update_business(session: AsyncSession, user: User, data: BusinessUpdate) -> Business:
    business = await get_business(session, user)
    changes = data.model_dump(exclude_unset=True)
    # Required fields: null means "leave as it is".
    for key in REQUIRED_BUSINESS_FIELDS:
        if changes.get(key) is None:
            changes.pop(key, None)
    if "timezone" in changes:
        check_timezone(changes["timezone"])
    if changes.get("email"):
        changes["email"] = changes["email"].lower()
    for key, value in changes.items():
        setattr(business, key, _clean(value))
    await session.commit()
    return business


async def list_branches(session: AsyncSession, user: User) -> list[Branch]:
    branches = await session.scalars(
        select(Branch).where(Branch.business_id == user.business_id).order_by(Branch.created_at)
    )
    return list(branches)


async def _check_price_list(session: AsyncSession, user: User, price_list_id: uuid.UUID | None) -> None:
    if price_list_id is None:
        return
    price_list = await session.get(PriceList, price_list_id)
    if price_list is None or price_list.business_id != user.business_id:
        raise AppError(404, "not_found", "Selling price group not found.")


async def create_branch(session: AsyncSession, user: User, data: BranchCreate) -> Branch:
    await _check_name_free(session, user, data.name)
    await _check_price_list(session, user, data.price_list_id)
    await check_limit(session, user.business_id, "branches")
    fields = {key: _clean(value) for key, value in data.model_dump(exclude={"name", "hours"}).items()}
    branch = Branch(
        business_id=user.business_id,
        name=data.name.strip(),
        hours=[h.model_dump() for h in data.hours] if data.hours else None,
        **fields,
    )
    session.add(branch)
    await session.commit()
    return branch


async def update_branch(
    session: AsyncSession, user: User, branch_id: uuid.UUID, data: BranchUpdate
) -> Branch:
    branch = await session.get(Branch, branch_id)
    if branch is None or branch.business_id != user.business_id:
        raise AppError(404, "not_found", "Branch not found.")
    changes = data.model_dump(exclude_unset=True)
    if changes.get("name") is None:
        changes.pop("name", None)
    else:
        changes["name"] = changes["name"].strip()
        if changes["name"].lower() != branch.name.lower():
            await _check_name_free(session, user, changes["name"])
    if changes.get("is_active") is None:
        changes.pop("is_active", None)
    elif changes["is_active"] is True and not branch.is_active:
        await check_limit(session, user.business_id, "branches")
    elif changes["is_active"] is False and branch.is_active:
        active = await session.scalar(
            select(func.count(Branch.id)).where(Branch.business_id == user.business_id, Branch.is_active)
        )
        if (active or 0) <= 1:
            raise AppError(409, "last_branch", "A business needs at least one active location.")
    if changes.get("price_list_id"):
        await _check_price_list(session, user, changes["price_list_id"])
    if "hours" in changes:
        changes["hours"] = [h.model_dump() for h in data.hours] if data.hours else None
    for key, value in changes.items():
        setattr(branch, key, _clean(value))
    await session.commit()
    return branch


async def _check_name_free(session: AsyncSession, user: User, name: str) -> None:
    taken = await session.scalar(
        select(Branch.id).where(
            Branch.business_id == user.business_id, func.lower(Branch.name) == name.strip().lower()
        )
    )
    if taken:
        raise AppError(409, "branch_exists", "A branch with this name already exists.")


def check_timezone(name: str) -> None:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise AppError(422, "invalid_timezone", "Unknown time zone.") from exc
