"""Setting up a shop for its owner: its locations and registers, and the activation codes sent with the devices.

What is made here belongs to the shop for good. (Rows made while "opened as owner" are test data and
are removed after two hours.) Codes are only kept hashed, so a sheet can't be shown twice: printing
again makes new ones.
"""

import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.admin.audit import audit
from app.modules.admin.models import PlatformAdmin
from app.modules.admin.schemas import StoreSetup
from app.modules.billing.models import Plan
from app.modules.billing.service import as_utc, check_limit
from app.modules.business.models import Branch, Business
from app.modules.business.stores import store_url
from app.modules.registers.models import Register
from app.modules.registers.service import MAX_REGISTERS, SHIPPED_CODE_HOURS, issue_code, take_away
from app.modules.sales.models import Sale

Stage = Literal["setup", "shipped", "paired", "live"]


class SetupRegister(BaseModel):
    id: uuid.UUID
    name: str
    paired: bool
    last_seen_at: datetime | None
    # A code that still works, waiting for its device.
    code_expires_at: datetime | None


class SetupStore(BaseModel):
    id: uuid.UUID
    name: str
    address: str | None
    stage: Stage
    shipped_at: datetime | None
    paired: int
    registers: list[SetupRegister]


class ShopSetup(BaseModel):
    stores: list[SetupStore]


class AddRegisters(BaseModel):
    count: int = Field(ge=1, le=20)


class Shipped(BaseModel):
    shipped: bool


class CodesFor(BaseModel):
    # One location, or every location when left out.
    branch_id: uuid.UUID | None = None


class SheetCode(BaseModel):
    store: str
    address: str | None
    register_name: str
    code: str


class CodeSheet(BaseModel):
    business: str
    # Where the codes are typed on the devices.
    activate_url: str
    expires_at: datetime
    codes: list[SheetCode]


async def _business(session: AsyncSession, business_id: uuid.UUID) -> Business:
    business = await session.get(Business, business_id)
    if business is None:
        raise AppError(404, "not_found", "Business not found.")
    return business


async def _store(session: AsyncSession, business_id: uuid.UUID, branch_id: uuid.UUID) -> Branch:
    branch = await session.get(Branch, branch_id)
    if branch is None or branch.business_id != business_id:
        raise AppError(404, "not_found", "Store not found.")
    if not branch.is_active:
        raise AppError(422, "bad_branch", "This store is closed.")
    return branch


def _address(branch: Branch) -> str | None:
    area = " ".join(x for x in (branch.state, branch.postal_code) if x)
    parts = [x for x in (branch.address, branch.address_line2, branch.city, area) if x]
    return ", ".join(parts) or None


def _fill(branch: Branch, store: StoreSetup) -> None:
    fields = store.model_dump(exclude={"registers", "hours", "price_list_id"})
    for key, value in fields.items():
        setattr(branch, key, (value.strip() or None) if isinstance(value, str) else value)


async def _room_for(session: AsyncSession, business: Business, adding: int) -> None:
    try:
        await check_limit(session, business.id, "branches", adding)
    except AppError as exc:
        plan = await session.get(Plan, business.plan_id) if business.plan_id else None
        raise AppError(
            403,
            "plan_limit",
            f"The {plan.name if plan else 'current'} plan allows {plan.max_branches if plan else 0} stores. "
            "Move the shop to a bigger plan, then add the rest.",
        ) from exc


async def _make_registers(session: AsyncSession, branch: Branch, count: int) -> None:
    """ "Store 2 · Counter 1", "... 2": register names are unique in the whole business."""
    names = list(
        await session.scalars(select(Register.name).where(Register.business_id == branch.business_id))
    )
    if len(names) + count > MAX_REGISTERS:
        raise AppError(422, "too_many", f"A business can have up to {MAX_REGISTERS} registers.")
    taken = {name.lower() for name in names}
    number = 0
    while count:
        number += 1
        name = f"{branch.name[:44].strip()} · Counter {number}"
        if name.lower() in taken:
            continue
        taken.add(name.lower())
        session.add(Register(business_id=branch.business_id, branch_id=branch.id, name=name))
        count -= 1
    await session.flush()


async def first_stores(session: AsyncSession, business: Business, stores: list[StoreSetup]) -> None:
    """A new shop's locations (not committed). The first one takes the place of its "Main branch"."""
    if not stores:
        return
    if len({s.name.lower() for s in stores}) != len(stores):
        raise AppError(422, "name_taken", "Give each store its own name.")
    if len(stores) > 1:
        await _room_for(session, business, len(stores) - 1)
    main = await session.scalar(select(Branch).where(Branch.business_id == business.id))
    for store in stores:
        branch = main or Branch(business_id=business.id, name=store.name)
        main = None
        _fill(branch, store)
        session.add(branch)
        await session.flush()
        await _make_registers(session, branch, store.registers)


async def add_store(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID, store: StoreSetup
) -> ShopSetup:
    business = await _business(session, business_id)
    if await session.scalar(
        select(Branch.id).where(
            Branch.business_id == business_id, func.lower(Branch.name) == store.name.lower()
        )
    ):
        raise AppError(409, "name_taken", "This shop already has a store with this name.")
    await _room_for(session, business, 1)
    branch = Branch(business_id=business_id, name=store.name)
    _fill(branch, store)
    session.add(branch)
    await session.flush()
    await _make_registers(session, branch, store.registers)
    audit(session, admin, "added_store", f"{branch.name}, registers: {store.registers}", business)
    await session.commit()
    return await shop_setup(session, business_id)


async def add_registers(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID, branch_id: uuid.UUID, count: int
) -> ShopSetup:
    business = await _business(session, business_id)
    branch = await _store(session, business_id, branch_id)
    await _make_registers(session, branch, count)
    audit(session, admin, "added_registers", f"{branch.name}: {count}", business)
    await session.commit()
    return await shop_setup(session, business_id)


async def remove_register(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID, register_id: uuid.UUID
) -> ShopSetup:
    business = await _business(session, business_id)
    register = await session.get(Register, register_id)
    if register is None or register.business_id != business_id or not register.is_active:
        raise AppError(404, "not_found", "Register not found.")
    name = register.name
    deleted = await take_away(session, register)
    note = "" if deleted else " (turned off, its history stays)"
    audit(session, admin, "removed_register", f"{name}{note}", business)
    await session.commit()
    return await shop_setup(session, business_id)


async def register_code(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID, register_id: uuid.UUID
) -> CodeSheet:
    """For a shop on the phone: its device lost the app, or was replaced. The device paired now keeps
    working until the code is used, and the owner is told when it is."""
    business = await _business(session, business_id)
    register = await session.get(Register, register_id)
    if register is None or register.business_id != business_id or not register.is_active:
        raise AppError(404, "not_found", "Register not found.")
    branch = await _store(session, business_id, register.branch_id)
    code = await issue_code(session, register)
    expires = register.pair_code_expires_at
    assert expires is not None
    audit(session, admin, "made_register_code", register.name, business)
    await session.commit()
    row = SheetCode(store=branch.name, address=_address(branch), register_name=register.name, code=code)
    return CodeSheet(
        business=business.name, activate_url=_activate_url(business), expires_at=expires, codes=[row]
    )


async def set_shipped(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID, branch_id: uuid.UUID, shipped: bool
) -> ShopSetup:
    business = await _business(session, business_id)
    branch = await _store(session, business_id, branch_id)
    if shipped != (branch.devices_shipped_at is not None):
        branch.devices_shipped_at = datetime.now(UTC) if shipped else None
        audit(session, admin, "devices_shipped" if shipped else "devices_not_shipped", branch.name, business)
        await session.commit()
    return await shop_setup(session, business_id)


def _activate_url(business: Business) -> str:
    return f"{store_url(business.slug) or get_settings().app_url}/activate"


async def pairing_codes(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID, branch_id: uuid.UUID | None
) -> CodeSheet:
    business = await _business(session, business_id)
    if branch_id:
        await _store(session, business_id, branch_id)
    query = (
        select(Register, Branch)
        .join(Branch, Branch.id == Register.branch_id)
        .where(
            Register.business_id == business_id,
            Register.is_active,
            Branch.is_active,
            Register.device_token_hash.is_(None),
            Register.admin_temp_until.is_(None),
        )
        .order_by(Branch.created_at, Branch.name, Register.name)
    )
    if branch_id:
        query = query.where(Register.branch_id == branch_id)
    codes = []
    expires: datetime | None = None
    for register, branch in (await session.execute(query)).all():
        code = await issue_code(session, register, SHIPPED_CODE_HOURS)
        expires = register.pair_code_expires_at
        codes.append(
            SheetCode(store=branch.name, address=_address(branch), register_name=register.name, code=code)
        )
    if expires is None:
        raise AppError(409, "nothing_to_pair", "Every register here already has its device.")
    audit(session, admin, "printed_pairing_codes", f"registers: {len(codes)}", business)
    await session.commit()
    return CodeSheet(
        business=business.name, activate_url=_activate_url(business), expires_at=expires, codes=codes
    )


async def shop_setup(session: AsyncSession, business_id: uuid.UUID) -> ShopSetup:
    await _business(session, business_id)
    branches = list(
        await session.scalars(
            select(Branch)
            .where(Branch.business_id == business_id, Branch.is_active, Branch.admin_temp_until.is_(None))
            .order_by(Branch.created_at, Branch.name)
        )
    )
    registers = list(
        await session.scalars(
            select(Register)
            .where(
                Register.business_id == business_id, Register.is_active, Register.admin_temp_until.is_(None)
            )
            .order_by(Register.name)
        )
    )
    selling = set(
        await session.scalars(
            select(Sale.branch_id)
            .where(Sale.business_id == business_id, Sale.kind == "sale", Sale.admin_temp_until.is_(None))
            .distinct()
        )
    )
    now = datetime.now(UTC)
    stores = []
    for branch in branches:
        mine = [r for r in registers if r.branch_id == branch.id]
        paired = sum(1 for r in mine if r.device_token_hash)
        stage: Stage = "setup"
        if branch.id in selling:
            stage = "live"
        elif mine and paired == len(mine):
            stage = "paired"
        elif branch.devices_shipped_at:
            stage = "shipped"
        rows = []
        for r in mine:
            expires = as_utc(r.pair_code_expires_at)
            rows.append(
                SetupRegister(
                    id=r.id,
                    name=r.name,
                    paired=r.device_token_hash is not None,
                    last_seen_at=as_utc(r.last_seen_at),
                    code_expires_at=expires if expires and expires > now else None,
                )
            )
        stores.append(
            SetupStore(
                id=branch.id,
                name=branch.name,
                address=_address(branch),
                stage=stage,
                shipped_at=as_utc(branch.devices_shipped_at),
                paired=paired,
                registers=rows,
            )
        )
    return ShopSetup(stores=stores)
