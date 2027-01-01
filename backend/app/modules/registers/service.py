"""Registers, cash drawers and the time clock (see models.py)."""

import hashlib
import re
import secrets
import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import Select, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import throttle
from app.core.errors import AppError
from app.core.periods import zone as shop_zone
from app.modules.auth.logins import device_of
from app.modules.auth.models import Role, User
from app.modules.business.models import Branch, Business
from app.modules.registers import approval
from app.modules.registers.models import DrawerEvent, DrawerSession, Register, TimeEntry, UserBranch
from app.modules.registers.pin_locks import locked_registers, open_locks, unlock
from app.modules.registers.schemas import (
    Activated,
    ActivateIn,
    ClockResult,
    ClockState,
    CountResult,
    DeviceInfo,
    DrawerCount,
    DrawerEnd,
    DrawerEventOut,
    DrawerMove,
    DrawerOpen,
    DrawerOut,
    DrawerPage,
    DrawerStart,
    Here,
    JobPick,
    OpenDrawer,
    Paired,
    PairIn,
    Printer,
    PrinterIn,
    RegisterIn,
    RegisterOut,
    RegisterUpdate,
    TimeEntryOut,
    TimeEntryPage,
    TimeEntryUpdate,
    Uncounted,
)
from app.modules.sales.models import Sale
from app.modules.shop_settings.schemas import DrawerSettings
from app.modules.staff.jobs import choices_for
from app.modules.team.permissions import can

MAX_REGISTERS = 50
PAIR_CODE_HOURS = 24
# Codes printed by OpalPOS for devices that are shipped to the shop.
SHIPPED_CODE_HOURS = 7 * 24
CODE_DIGITS = 8  # numbers only, so a number pad is enough; shown as 1234-5678
MAX_SHIFT = timedelta(hours=24)
CENT = Decimal("0.01")

VERSION = re.compile(r"^[A-Za-z0-9._-]{1,40}$")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _as_utc(value: datetime) -> datetime:
    """SQLite drops the timezone; Postgres keeps it."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _clean_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


async def issue_code(session: AsyncSession, register: Register, hours: int = PAIR_CODE_HOURS) -> str:
    """A new code for this register, one that no other register (of any shop) has. Not committed."""
    while True:
        raw = "".join(secrets.choice("0123456789") for _ in range(CODE_DIGITS))
        if not await session.scalar(select(Register.id).where(Register.pair_code_hash == _sha(raw))):
            break
    register.pair_code_hash = _sha(raw)
    register.pair_code_expires_at = datetime.now(UTC) + timedelta(hours=hours)
    return f"{raw[:4]}-{raw[4:]}"


# ---------- who may work where ----------


async def branch_ids_of(session: AsyncSession, user: User) -> list[uuid.UUID]:
    """The person's locations; empty means every location."""
    if user.role == Role.Owner:
        return []
    return list(await session.scalars(select(UserBranch.branch_id).where(UserBranch.user_id == user.id)))


async def branch_ids_for(
    session: AsyncSession, user_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[uuid.UUID]]:
    if not user_ids:
        return {}
    found: dict[uuid.UUID, list[uuid.UUID]] = {}
    for user_id, branch_id in await session.execute(
        select(UserBranch.user_id, UserBranch.branch_id).where(UserBranch.user_id.in_(user_ids))
    ):
        found.setdefault(user_id, []).append(branch_id)
    return found


async def works_at(session: AsyncSession, user: User, branch_id: uuid.UUID) -> bool:
    ids = await branch_ids_of(session, user)
    return not ids or branch_id in ids


async def set_user_branches(
    session: AsyncSession, business_id: uuid.UUID, user: User, branch_ids: list[uuid.UUID]
) -> None:
    wanted = set(branch_ids)
    if wanted:
        owned = set(
            await session.scalars(
                select(Branch.id).where(Branch.business_id == business_id, Branch.id.in_(wanted))
            )
        )
        if owned != wanted:
            raise AppError(422, "bad_branch", "Pick locations of your own business.")
    await session.execute(delete(UserBranch).where(UserBranch.user_id == user.id))
    for branch_id in wanted:
        session.add(UserBranch(user_id=user.id, branch_id=branch_id))


# ---------- registers (back office) ----------


async def _branch(session: AsyncSession, business_id: uuid.UUID, branch_id: uuid.UUID) -> Branch:
    branch = await session.get(Branch, branch_id)
    if branch is None or branch.business_id != business_id:
        raise AppError(422, "bad_branch", "Pick one of your locations.")
    return branch


async def _register(session: AsyncSession, actor: User, register_id: uuid.UUID) -> Register:
    register = await session.get(Register, register_id)
    if register is None or register.business_id != actor.business_id:
        raise AppError(404, "not_found", "Register not found.")
    return register


async def _open_session(session: AsyncSession, register_id: uuid.UUID) -> DrawerSession | None:
    found: DrawerSession | None = await session.scalar(
        select(DrawerSession).where(DrawerSession.open_register_id == register_id)
    )
    return found


ZERO = (Decimal(0), Decimal(0), Decimal(0), Decimal(0))


async def _moves(
    session: AsyncSession, session_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[Decimal, Decimal, Decimal, Decimal]]:
    """Per drawer: (paid in, paid out, dropped in the safe, cash from sales less cash refunds).
    Counts move no cash."""
    if not session_ids:
        return {}
    found: dict[uuid.UUID, tuple[Decimal, Decimal, Decimal, Decimal]] = {}
    for session_id, kind, total in await session.execute(
        select(DrawerEvent.session_id, DrawerEvent.kind, func.sum(DrawerEvent.amount))
        .where(DrawerEvent.session_id.in_(session_ids), DrawerEvent.kind.not_in(("count", "open")))
        .group_by(DrawerEvent.session_id, DrawerEvent.kind)
    ):
        pay_in, pay_out, drops, sales = found.get(session_id, ZERO)
        amount = Decimal(total or 0)
        if kind == "pay_in":
            pay_in += amount
        elif kind == "drop":
            drops -= amount
        else:
            pay_out -= amount
        found[session_id] = (pay_in, pay_out, drops, sales)
    from app.modules.sales.service import cash_by_drawer

    for session_id, cash in (await cash_by_drawer(session, session_ids)).items():
        pay_in, pay_out, drops, _ = found.get(session_id, ZERO)
        found[session_id] = (pay_in, pay_out, drops, cash)
    return found


def _expected(drawer: DrawerSession, totals: tuple[Decimal, Decimal, Decimal, Decimal]) -> Decimal:
    pay_in, pay_out, drops, sales = totals
    return drawer.opening_cash + pay_in - pay_out - drops + sales


async def _blind(session: AsyncSession, user: User) -> bool:
    """Blind count is on and this person can't see the expected cash (managers can)."""
    rules = await drawer_rules(session, user.business_id)
    return rules.blind_count and not await can(session, user, "registers.view")


async def drawer_rules(session: AsyncSession, business_id: uuid.UUID) -> DrawerSettings:
    from app.modules.shop_settings.models import ShopSettings

    row = await session.get(ShopSettings, business_id)
    return DrawerSettings.model_validate((row.drawer if row else None) or {})


async def _names(session: AsyncSession, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    wanted = {i for i in ids if i}
    if not wanted:
        return {}
    return {i: n for i, n in await session.execute(select(User.id, User.name).where(User.id.in_(wanted)))}


async def _register_rows(
    session: AsyncSession, registers: list[Register], viewer: User | None = None
) -> list[RegisterOut]:
    """viewer: hide the expected cash from them when blind count is on."""
    branches = {
        b.id: b.name
        for b in await session.scalars(select(Branch).where(Branch.id.in_({r.branch_id for r in registers})))
    }
    drawers = {
        d.register_id: d
        for d in await session.scalars(
            select(DrawerSession).where(DrawerSession.open_register_id.in_([r.id for r in registers]))
        )
    }
    moves = await _moves(session, [d.id for d in drawers.values()])
    names = await _names(session, {d.opened_by_id for d in drawers.values()})
    from app.modules.staff.models import Department

    dept_ids = {r.department_id for r in registers if r.department_id}
    departments = (
        dict(
            (
                await session.execute(
                    select(Department.id, Department.name).where(Department.id.in_(dept_ids))
                )
            ).all()
        )
        if dept_ids
        else {}
    )
    blind = viewer is not None and await _blind(session, viewer)
    rules = await drawer_rules(session, registers[0].business_id) if registers else DrawerSettings()
    locked = await locked_registers(session, [r.id for r in registers])
    rows = []
    for r in registers:
        drawer = drawers.get(r.id)
        open_drawer = None
        if drawer is not None:
            totals = moves.get(drawer.id, ZERO)
            expected = _expected(drawer, totals)
            open_drawer = OpenDrawer(
                id=drawer.id,
                opened_at=_as_utc(drawer.opened_at),
                opened_by=names.get(drawer.opened_by_id) if drawer.opened_by_id else None,
                opening_cash=drawer.opening_cash,
                drops=totals[2],
                expected_cash=None if blind else expected,
                blind=blind,
                drop_due=rules.drop_over > 0 and expected > rules.drop_over,
            )
        rows.append(
            RegisterOut(
                id=r.id,
                name=r.name,
                branch_id=r.branch_id,
                branch_name=branches.get(r.branch_id, ""),
                department_id=r.department_id,
                department_name=departments.get(r.department_id) if r.department_id else None,
                is_active=r.is_active,
                paired=r.device_token_hash is not None,
                device_name=r.device_name,
                device_serial=r.device_serial,
                device_serial_kind=r.device_serial_kind,
                pin_locked_until=locked.get(r.id),
                paired_at=r.paired_at,
                last_seen_at=r.last_seen_at,
                drawer=open_drawer,
                printer=Printer.model_validate(r.printer) if r.printer else None,
            )
        )
    return rows


async def list_registers(session: AsyncSession, actor: User) -> list[RegisterOut]:
    registers = list(
        await session.scalars(
            select(Register)
            .where(Register.business_id == actor.business_id)
            .order_by(Register.is_active.desc(), Register.name)
        )
    )
    return await _register_rows(session, registers)


async def _check_name(session: AsyncSession, actor: User, name: str, skip: uuid.UUID | None) -> None:
    query = select(Register.id).where(
        Register.business_id == actor.business_id, func.lower(Register.name) == name.lower()
    )
    if skip:
        query = query.where(Register.id != skip)
    if await session.scalar(query):
        raise AppError(409, "name_taken", "Another register already has this name.")


async def create_register(session: AsyncSession, actor: User, data: RegisterIn) -> RegisterOut:
    branch = await _branch(session, actor.business_id, data.branch_id)
    if not branch.is_active:
        raise AppError(422, "bad_branch", "This location is closed.")
    name = data.name.strip()
    await _check_name(session, actor, name, None)
    count = await session.scalar(
        select(func.count(Register.id)).where(Register.business_id == actor.business_id)
    )
    if (count or 0) >= MAX_REGISTERS:
        raise AppError(422, "too_many", f"A business can have up to {MAX_REGISTERS} registers.")
    if data.department_id:
        from app.modules.staff.service import check_register_department

        await check_register_department(session, actor.business_id, branch.id, data.department_id)
    register = Register(
        business_id=actor.business_id, branch_id=branch.id, name=name, department_id=data.department_id
    )
    session.add(register)
    code = await issue_code(session, register)
    await session.commit()
    return await _with_code(session, register, code)


async def _with_code(session: AsyncSession, register: Register, code: str) -> RegisterOut:
    row = (await _register_rows(session, [register]))[0]
    row.pair_code = code
    row.pair_code_expires_at = register.pair_code_expires_at
    return row


async def update_register(
    session: AsyncSession, actor: User, register_id: uuid.UUID, data: RegisterUpdate
) -> RegisterOut:
    register = await _register(session, actor, register_id)
    open_drawer = await _open_session(session, register.id)
    if data.name is not None:
        await _check_name(session, actor, data.name.strip(), register.id)
        register.name = data.name.strip()
    if data.branch_id is not None and data.branch_id != register.branch_id:
        if open_drawer:
            raise AppError(409, "drawer_open", "End this register's cash drawer before moving it.")
        branch = await _branch(session, actor.business_id, data.branch_id)
        if not branch.is_active:
            raise AppError(422, "bad_branch", "This location is closed.")
        register.branch_id = branch.id
        register.department_id = None  # departments belong to one location
    if "department_id" in data.model_fields_set:
        if data.department_id:
            from app.modules.staff.service import check_register_department

            await check_register_department(
                session, actor.business_id, register.branch_id, data.department_id
            )
        register.department_id = data.department_id
    if data.is_active is not None and data.is_active != register.is_active:
        if not data.is_active:
            if open_drawer:
                raise AppError(409, "drawer_open", "End this register's cash drawer before turning it off.")
            _unpair(register)
        register.is_active = data.is_active
    await session.commit()
    return (await _register_rows(session, [register]))[0]


def _unpair(register: Register) -> None:
    register.device_token_hash = None
    register.device_name = None
    register.paired_at = None
    register.pair_code_hash = None
    register.pair_code_expires_at = None


async def new_code(session: AsyncSession, actor: User, register_id: uuid.UUID) -> RegisterOut:
    """A fresh activation code. The device paired now keeps working until another one uses the code."""
    register = await _register(session, actor, register_id)
    if not register.is_active:
        raise AppError(422, "register_off", "Turn this register on first.")
    code = await issue_code(session, register)
    await session.commit()
    return await _with_code(session, register, code)


async def unpair(session: AsyncSession, actor: User, register_id: uuid.UUID) -> RegisterOut:
    register = await _register(session, actor, register_id)
    _unpair(register)
    await session.commit()
    return (await _register_rows(session, [register]))[0]


async def unlock_pins(session: AsyncSession, actor: User, register_id: uuid.UUID) -> RegisterOut:
    register = await _register(session, actor, register_id)
    await unlock(session, actor, register)
    return (await _register_rows(session, [register], actor))[0]


async def _has_history(session: AsyncSession, register: Register) -> bool:
    """Card sales need no drawer, so both are looked at."""
    drawers = select(DrawerSession.id).where(DrawerSession.register_id == register.id).limit(1)
    sales = select(Sale.id).where(Sale.register_id == register.id).limit(1)
    return bool(await session.scalar(drawers) or await session.scalar(sales))


async def delete_register(session: AsyncSession, actor: User, register_id: uuid.UUID) -> None:
    register = await _register(session, actor, register_id)
    if await _has_history(session, register):
        raise AppError(
            409, "has_history", "This register has sales or cash drawer history. Turn it off instead."
        )
    await session.delete(register)
    await session.commit()


async def take_away(session: AsyncSession, register: Register) -> bool:
    """For a SaaS admin setting the shop up (not committed). A register that was never used is deleted
    (True); one with sales or drawer history is unpaired and turned off, so its history keeps its name."""
    if await _open_session(session, register.id):
        raise AppError(409, "drawer_open", "This register's cash drawer is open. End the drawer first.")
    if await _has_history(session, register):
        _unpair(register)
        register.is_active = False
        return False
    await session.delete(register)
    return True


# ---------- the paired device ----------


async def pair(session: AsyncSession, user: User, data: PairIn, user_agent: str | None) -> Paired:
    await throttle.attempt(session, throttle.PAIR, str(user.id))
    register = await session.scalar(
        select(Register).where(
            Register.business_id == user.business_id,
            Register.pair_code_hash == _sha(_clean_code(data.code)),
        )
    )
    if register is None or not _code_works(register):
        raise BAD_CODE
    token = _claim(register, data)
    await open_locks(session, register)
    await throttle.clear(session, throttle.PAIR, str(user.id))
    if user.role != Role.Owner:
        await _tell_owners(session, register, f"{device_of(user_agent)}, by {user.name}.")
    await session.commit()
    return Paired(device_token=token, device=(await _register_rows(session, [register]))[0])


async def _tell_owners(session: AsyncSession, register: Register, how: str) -> None:
    """A code in the wrong hands doesn't go unseen."""
    from app.modules.notifications.service import notify_owners

    await notify_owners(
        session,
        register.business_id,
        kind="register_activated",
        title=f"{register.name} was set up on a device",
        body=f"{how} Not you or your team? Unpair it now.",
        link="/settings/registers",
    )


async def _count_wrong_code(session: AsyncSession) -> None:
    """Over all addresses together. The OpalPOS team hears when it becomes too many."""
    from app.modules.admin.models import AdminRole
    from app.modules.notifications.service import notify_admins

    try:
        await throttle.attempt(session, throttle.ACTIVATE_ALL, "all")
    except throttle.Locked as error:
        if error.fresh:
            await notify_admins(
                session,
                list(AdminRole),
                kind="codes_guessed",
                level="warning",
                title="Someone may be guessing activation codes",
                body=f"More than {throttle.ACTIVATE_ALL.tries} wrong codes in an hour. "
                f"For the next hour each address gets {throttle.ACTIVATE_IP_BUSY.tries} tries.",
                link="/admin/registers",
            )
            await session.commit()


async def _activation_register(session: AsyncSession, data: ActivateIn) -> tuple[Register, Business] | None:
    register = await session.scalar(
        select(Register).where(Register.pair_code_hash == _sha(_clean_code(data.code)))
    )
    if register is None or not _code_works(register):
        return None
    business = await session.get(Business, register.business_id)
    if business is None or (data.store and data.store != business.slug):
        return None
    return register, business


BAD_CODE = AppError(
    400, "bad_code", "This code is wrong or has expired. Make a new one under Settings → Registers."
)


def _code_works(register: Register) -> bool:
    expires = register.pair_code_expires_at
    return register.is_active and expires is not None and _as_utc(expires) >= datetime.now(UTC)


def _claim(register: Register, data: PairIn) -> str:
    """This device is the register from now on: returns its secret; the code can't be used again."""
    token = secrets.token_urlsafe(32)
    register.device_token_hash = _sha(token)
    register.device_name = (data.device_name or "").strip() or None
    register.device_serial = data.device_serial
    register.device_serial_kind = data.device_serial_kind if data.device_serial else None
    register.paired_at = register.last_seen_at = datetime.now(UTC)
    register.pair_code_hash = None
    register.pair_code_expires_at = None
    return token


async def activate(session: AsyncSession, data: ActivateIn, ip: str, user_agent: str | None) -> Activated:
    """Pair with the code alone, nobody logged in: a device OpalPOS shipped, or a manager's new one.
    The owners are told, so a code in the wrong hands doesn't go unseen."""
    from app.modules.auth.deps import ensure_active, refuse_if_blocked

    ip = throttle.network_of(ip)
    await throttle.attempt(session, throttle.ACTIVATE_IP, ip)
    busy = bool(await throttle.locked_until(session, [(throttle.ACTIVATE_ALL, "all")]))
    if busy:
        await throttle.attempt(session, throttle.ACTIVATE_IP_BUSY, ip)
    found = await _activation_register(session, data)
    if found is None:
        await _count_wrong_code(session)
        raise BAD_CODE
    register, business = found
    # The code is right, so it may say why; and it stays unused until the shop is open.
    ensure_active(business)
    refuse_if_blocked(business)
    token = _claim(register, data)
    await open_locks(session, register)
    info = await _device_info(session, register)
    await _tell_owners(session, register, f"{device_of(user_agent)}, with its activation code.")
    await throttle.forgive(session, throttle.ACTIVATE_IP, ip)
    if busy:
        await throttle.forgive(session, throttle.ACTIVATE_IP_BUSY, ip)
    await session.commit()
    return Activated(device_token=token, **info.model_dump())


async def _device_info(session: AsyncSession, register: Register) -> DeviceInfo:
    branch = await session.get(Branch, register.branch_id)
    business = await session.get(Business, register.business_id)
    return DeviceInfo(
        register_name=register.name,
        branch_name=branch.name if branch else "",
        shop_name=business.name if business else "",
    )


async def register_of_device(session: AsyncSession, token: str | None) -> Register:
    """The register this device is, before anyone logged in."""
    register = (
        await session.scalar(select(Register).where(Register.device_token_hash == _sha(token)))
        if token
        else None
    )
    if register is None or not register.is_active:
        raise AppError(409, "not_paired", "This device isn't a register yet. Set it up with a code.")
    return register


async def device_info(session: AsyncSession, token: str | None) -> DeviceInfo:
    return await _device_info(session, await register_of_device(session, token))


async def device_register(session: AsyncSession, user: User, token: str | None) -> Register:
    """The register this device is paired as, or 409 not_paired."""
    register = (
        await session.scalar(select(Register).where(Register.device_token_hash == _sha(token)))
        if token
        else None
    )
    if register is None or register.business_id != user.business_id or not register.is_active:
        raise AppError(409, "not_paired", "This device isn't a register yet. Pair it with a code.")
    register.last_seen_at = datetime.now(UTC)
    return register


async def _clock_state(session: AsyncSession, user: User) -> ClockState:
    entry = await session.scalar(select(TimeEntry).where(TimeEntry.open_user_id == user.id))
    if entry is None:
        return ClockState(clocked_in=False, since=None, branch_name=None)
    branch = await session.get(Branch, entry.branch_id)
    from app.modules.staff.models import Job

    job = await session.get(Job, entry.job_id) if entry.job_id else None
    return ClockState(
        clocked_in=True,
        since=_as_utc(entry.clock_in),
        branch_name=branch.name if branch else None,
        job_name=job.name if job else None,
    )


async def here(
    session: AsyncSession,
    user: User,
    token: str | None,
    app_version: str | None = None,
    user_agent: str | None = None,
) -> Here:
    register = await device_register(session, user, token)
    if app_version and VERSION.match(app_version):
        register.app_version = app_version
    if user_agent:
        register.browser = device_of(user_agent)[:60]
    await session.commit()
    rules = await drawer_rules(session, user.business_id)
    return Here(
        uncounted=await _uncounted_out(session, user, register),
        starting_cash=rules.starting_cash,
        device=(await _register_rows(session, [register], user))[0],
        allowed_here=await works_at(session, user, register.branch_id),
        can_use_drawer=await can(session, user, "drawer.use"),
        clock=await _clock_state(session, user),
        jobs=[JobPick(id=c.id, name=c.name) for c in await choices_for(session, user)],
    )


async def _for_drawer(session: AsyncSession, user: User, token: str | None) -> Register:
    register = await device_register(session, user, token)
    if not await can(session, user, "drawer.use"):
        raise AppError(403, "forbidden", "You don't have permission to use the cash drawer.")
    if not await works_at(session, user, register.branch_id):
        raise AppError(403, "not_this_location", "You aren't set up to work at this location.")
    return register


async def start_drawer(session: AsyncSession, user: User, token: str | None, data: DrawerStart) -> Here:
    register = await _for_drawer(session, user, token)
    if await _open_session(session, register.id):
        raise AppError(409, "drawer_open", "This register's drawer is already started.")
    if data.last_counted is not None and (last := await _uncounted(session, register.id)):
        await _finish_count(session, user, register, last, data.last_counted, data.approver_pin)
    session.add(
        DrawerSession(
            business_id=user.business_id,
            branch_id=register.branch_id,
            register_id=register.id,
            open_register_id=register.id,
            opened_by_id=user.id,
            opened_at=datetime.now(UTC),
            opening_cash=data.opening_cash,
        )
    )
    try:
        await session.commit()
    except IntegrityError as exc:  # started at the same moment on another tab
        await session.rollback()
        raise AppError(409, "drawer_open", "This register's drawer is already started.") from exc
    return await here(session, user, token)


async def move_cash(session: AsyncSession, user: User, token: str | None, data: DrawerMove) -> Here:
    register = await _for_drawer(session, user, token)
    drawer = await _open_session(session, register.id)
    if drawer is None:
        raise AppError(409, "drawer_closed", "Start the cash drawer first.")
    note = (data.note or "").strip()
    if data.kind != "drop" and not note:
        raise AppError(422, "note_needed", "Add the reason.")
    amount = data.amount if data.kind == "pay_in" else -data.amount
    approver_id = None
    if data.kind in ("pay_out", "drop"):
        if _expected(drawer, (await _moves(session, [drawer.id])).get(drawer.id, ZERO)) < data.amount:
            raise AppError(422, "not_enough_cash", "There isn't that much cash in the drawer.")
    if data.kind == "pay_out":
        rules = await approval.settings_of(session, user.business_id)
        approver_id = await approval.approve(
            session,
            user,
            register,
            needed=rules.pay_out and data.amount > rules.pay_out_over,
            pin=data.approver_pin,
            what="This pay out",
        )
    session.add(
        DrawerEvent(
            session_id=drawer.id,
            kind=data.kind,
            amount=amount,
            note=note or ("Safe drop" if data.kind == "drop" else None),
            user_id=user.id,
            approved_by_id=approver_id,
        )
    )
    await session.commit()
    return await here(session, user, token)


async def open_by_hand(session: AsyncSession, user: User, token: str | None, data: DrawerOpen) -> Here:
    """The drawer opened without a sale (to give change, count it…): kept with who did it."""
    register = await _for_drawer(session, user, token)
    drawer = await _open_session(session, register.id)
    if drawer is None:
        raise AppError(409, "drawer_closed", "Start the cash drawer first.")
    session.add(
        DrawerEvent(
            session_id=drawer.id,
            kind="open",
            amount=Decimal(0),
            note=(data.note or "").strip() or "Opened without a sale",
            user_id=user.id,
        )
    )
    await session.commit()
    return await here(session, user, token)


async def set_printer(session: AsyncSession, user: User, token: str | None, data: PrinterIn) -> Here:
    register = await device_register(session, user, token)
    register.printer = data.printer.model_dump() if data.printer else None
    await session.commit()
    return await here(session, user, token)


async def count_drawer(
    session: AsyncSession, user: User, token: str | None, data: DrawerCount
) -> CountResult:
    """A count during the day, e.g. when one cashier hands the drawer to the next. Moves no cash."""
    register = await _for_drawer(session, user, token)
    drawer = await _open_session(session, register.id)
    if drawer is None:
        raise AppError(409, "drawer_closed", "Start the cash drawer first.")
    expected = _expected(drawer, (await _moves(session, [drawer.id])).get(drawer.id, ZERO))
    session.add(
        DrawerEvent(
            session_id=drawer.id,
            kind="count",
            amount=data.counted_cash,
            expected=expected,
            note=(data.note or "").strip() or None,
            user_id=user.id,
        )
    )
    await session.commit()
    if await _blind(session, user):
        return CountResult(counted_cash=data.counted_cash)
    return CountResult(
        counted_cash=data.counted_cash,
        expected_cash=expected,
        difference=(data.counted_cash - expected).quantize(CENT),
    )


def money_text(value: Decimal) -> str:
    sign = "-" if value < 0 else "+"
    return f"{sign}${abs(value):,.2f}"


async def _uncounted(session: AsyncSession, register_id: uuid.UUID) -> DrawerSession | None:
    last: DrawerSession | None = await session.scalar(
        select(DrawerSession)
        .where(DrawerSession.register_id == register_id)
        .order_by(DrawerSession.opened_at.desc())
        .limit(1)
    )
    if last is None or last.closed_at is None or last.counted_cash is not None:
        return None
    return last


async def _uncounted_out(session: AsyncSession, user: User, register: Register) -> Uncounted | None:
    last = await _uncounted(session, register.id)
    if last is None:
        return None
    return Uncounted(
        id=last.id,
        opened_at=_as_utc(last.opened_at),
        expected_cash=None if await _blind(session, user) else last.expected_cash,
    )


async def _finish_count(
    session: AsyncSession,
    user: User,
    register: Register,
    drawer: DrawerSession,
    counted: Decimal,
    pin: str | None,
) -> None:
    """Close the books on a drawer: what it should hold, what was counted, who counted it."""
    expected = _expected(drawer, (await _moves(session, [drawer.id])).get(drawer.id, ZERO))
    rules = await approval.settings_of(session, user.business_id)
    blind = await _blind(session, user)
    drawer.close_approved_by_id = await approval.approve(
        session,
        user,
        register,
        needed=rules.cash_difference and abs(counted - expected) > rules.cash_difference_over,
        pin=pin,
        # A blind count doesn't tell the cashier how far off they are.
        what="This count" if blind else f"A cash difference of {money_text(counted - expected)}",
    )
    drawer.expected_cash = expected
    drawer.counted_cash = counted
    drawer.closed_by_id = user.id


async def count_closed(
    session: AsyncSession, actor: User, drawer_id: uuid.UUID, data: DrawerEnd
) -> DrawerOut:
    """Back office: add the count to a drawer the nightly job ended."""
    drawer = await session.get(DrawerSession, drawer_id)
    if drawer is None or drawer.business_id != actor.business_id:
        raise AppError(404, "not_found", "Cash drawer not found.")
    if not await can(session, actor, "drawer.use"):
        raise AppError(403, "forbidden", "You don't have permission to use the cash drawer.")
    if not await works_at(session, actor, drawer.branch_id):
        raise AppError(403, "not_this_location", "You aren't set up to work at this location.")
    if drawer.closed_at is None:
        raise AppError(409, "drawer_open", "This drawer is still open. End it on its register.")
    if drawer.counted_cash is not None:
        raise AppError(409, "already_counted", "This drawer is already counted.")
    register = await _register(session, actor, drawer.register_id)
    await _finish_count(session, actor, register, drawer, data.counted_cash, data.approver_pin)
    drawer.note = (data.note or "").strip() or drawer.note
    await session.commit()
    return await drawer_detail(session, actor, drawer.id)


def _last_cutoff(now: datetime, timezone: str, at: str) -> datetime:
    """The latest time drawers had to end, in UTC. `at` is "HH:MM" in the shop's time zone."""
    zone = shop_zone(timezone)
    local = now.astimezone(zone)
    cutoff = datetime.combine(local.date(), time.fromisoformat(at), zone)
    if cutoff > local:
        cutoff = datetime.combine(local.date() - timedelta(days=1), time.fromisoformat(at), zone)
    return cutoff.astimezone(UTC)


async def close_overnight(session: AsyncSession, now: datetime | None = None) -> str:
    """End drawers left open past the shop's closing time (midnight unless they changed it).

    Runs every few minutes, so each time zone gets its own midnight and a missed run catches up.
    The cash isn't counted: that is done at the next start, or by a manager in Cash drawers."""
    now = now or datetime.now(UTC)
    shops = (
        await session.execute(
            select(Business.id, Business.timezone).where(
                Business.id.in_(
                    select(DrawerSession.business_id).where(DrawerSession.open_register_id.is_not(None))
                )
            )
        )
    ).all()
    closed = 0
    for business_id, timezone in shops:
        rules = await drawer_rules(session, business_id)
        if not rules.auto_close:
            continue
        drawers = list(
            await session.scalars(
                select(DrawerSession)
                .where(
                    DrawerSession.business_id == business_id,
                    DrawerSession.open_register_id.is_not(None),
                    DrawerSession.opened_at < _last_cutoff(now, timezone, rules.auto_close_at),
                )
                .with_for_update(skip_locked=True)
            )
        )
        moves = await _moves(session, [d.id for d in drawers])
        for drawer in drawers:
            drawer.expected_cash = _expected(drawer, moves.get(drawer.id, ZERO))
            drawer.closed_at = now
            drawer.open_register_id = None
            drawer.auto_closed = True
        closed += len(drawers)
        await session.commit()
    return f"Ended {closed} drawers"


async def end_drawer(session: AsyncSession, user: User, token: str | None, data: DrawerEnd) -> DrawerOut:
    register = await _for_drawer(session, user, token)
    drawer = await _open_session(session, register.id)
    if drawer is None:
        raise AppError(409, "drawer_closed", "This register's drawer isn't started.")
    await _finish_count(session, user, register, drawer, data.counted_cash, data.approver_pin)
    drawer.closed_at = datetime.now(UTC)
    drawer.open_register_id = None
    drawer.note = (data.note or "").strip() or None
    await session.commit()
    out = await drawer_detail(session, user, drawer.id)
    if await _blind(session, user):
        out.expected_cash = None
        out.difference = None
        for event in out.events:
            event.expected = None
    return out


async def clock(
    session: AsyncSession, user: User, token: str | None, action: str, job_id: uuid.UUID | None = None
) -> ClockResult:
    register = await device_register(session, user, token)
    now = datetime.now(UTC)
    current = await session.scalar(select(TimeEntry).where(TimeEntry.open_user_id == user.id))
    ended_elsewhere = None
    if action == "out":
        if current is None:
            raise AppError(409, "not_clocked_in", "You aren't clocked in.")
        current.clock_out = now
        current.open_user_id = None
    else:
        if not await works_at(session, user, register.branch_id):
            raise AppError(403, "not_this_location", "You aren't set up to work at this location.")
        if current is not None and current.branch_id == register.branch_id:
            raise AppError(409, "clocked_in", "You're already clocked in here.")
        from app.modules.staff.jobs import pick_for_clock_in

        job, rate = await pick_for_clock_in(session, user, job_id)
        if current is not None:
            # Moved to another store mid-day: the shift there ends now, a new one starts here.
            other = await session.get(Branch, current.branch_id)
            ended_elsewhere = other.name if other else "another location"
            current.clock_out = now
            current.open_user_id = None
            await session.flush()
        session.add(
            TimeEntry(
                business_id=user.business_id,
                user_id=user.id,
                branch_id=register.branch_id,
                register_id=register.id,
                # The register's department, else theirs if it is at this location.
                department_id=register.department_id
                or await _home_department_at(session, user, register.branch_id),
                job_id=job,
                hourly_rate=rate,
                open_user_id=user.id,
                clock_in=now,
            )
        )
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(409, "clocked_in", "You're already clocked in.") from exc
    return ClockResult(clock=await _clock_state(session, user), ended_elsewhere=ended_elsewhere)


async def _home_department_at(session: AsyncSession, user: User, branch_id: uuid.UUID) -> uuid.UUID | None:
    if user.department_id is None or user.home_branch_id != branch_id:
        return None
    return user.department_id


# ---------- reports (back office) ----------


async def _day_bounds(session: AsyncSession, business_id: uuid.UUID, day: date, end: bool) -> datetime:
    """Start of a day (or of the next day) in the shop's time zone, in UTC."""
    business = await session.get(Business, business_id)
    zone = ZoneInfo(business.timezone if business else "America/New_York")
    local = datetime.combine(day + timedelta(days=1) if end else day, time(), zone)
    return local.astimezone(UTC)


def _drawer_out(
    d: DrawerSession,
    registers: dict[uuid.UUID, str],
    branches: dict[uuid.UUID, str],
    names: dict[uuid.UUID, str],
    moves: tuple[Decimal, Decimal, Decimal, Decimal],
) -> DrawerOut:
    pay_in, pay_out, drops, cash_sales = moves
    expected = d.expected_cash if d.expected_cash is not None else _expected(d, moves)
    return DrawerOut(
        id=d.id,
        register_id=d.register_id,
        register_name=registers.get(d.register_id, ""),
        branch_id=d.branch_id,
        branch_name=branches.get(d.branch_id, ""),
        opened_at=_as_utc(d.opened_at),
        opened_by=names.get(d.opened_by_id) if d.opened_by_id else None,
        opening_cash=d.opening_cash,
        pay_in=pay_in,
        pay_out=pay_out,
        drops=drops,
        cash_sales=cash_sales,
        expected_cash=expected,
        closed_at=_as_utc(d.closed_at) if d.closed_at else None,
        closed_by=names.get(d.closed_by_id) if d.closed_by_id else None,
        counted_cash=d.counted_cash,
        difference=(d.counted_cash - expected).quantize(CENT) if d.counted_cash is not None else None,
        note=d.note,
        close_approved_by=names.get(d.close_approved_by_id) if d.close_approved_by_id else None,
        auto_closed=d.auto_closed,
    )


async def _drawer_rows(session: AsyncSession, drawers: list[DrawerSession]) -> list[DrawerOut]:
    registers = {
        i: n
        for i, n in await session.execute(
            select(Register.id, Register.name).where(Register.id.in_({d.register_id for d in drawers}))
        )
    }
    branches = {
        i: n
        for i, n in await session.execute(
            select(Branch.id, Branch.name).where(Branch.id.in_({d.branch_id for d in drawers}))
        )
    }
    names = await _names(
        session,
        {d.opened_by_id for d in drawers}
        | {d.closed_by_id for d in drawers}
        | {d.close_approved_by_id for d in drawers},
    )
    moves = await _moves(session, [d.id for d in drawers])
    return [_drawer_out(d, registers, branches, names, moves.get(d.id, ZERO)) for d in drawers]


async def list_drawers(
    session: AsyncSession,
    actor: User,
    *,
    branch_id: uuid.UUID | None,
    register_id: uuid.UUID | None,
    status: str | None,
    date_from: date | None,
    date_to: date | None,
    page: int,
    page_size: int,
) -> DrawerPage:
    query: Select[DrawerSession] = select(DrawerSession).where(DrawerSession.business_id == actor.business_id)
    if branch_id:
        query = query.where(DrawerSession.branch_id == branch_id)
    if register_id:
        query = query.where(DrawerSession.register_id == register_id)
    if status == "open":
        query = query.where(DrawerSession.closed_at.is_(None))
    elif status == "closed":
        query = query.where(DrawerSession.closed_at.is_not(None))
    elif status == "uncounted":
        query = query.where(DrawerSession.closed_at.is_not(None), DrawerSession.counted_cash.is_(None))
    if date_from:
        query = query.where(
            DrawerSession.opened_at >= await _day_bounds(session, actor.business_id, date_from, False)
        )
    if date_to:
        query = query.where(
            DrawerSession.opened_at < await _day_bounds(session, actor.business_id, date_to, True)
        )
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    drawers = list(
        await session.scalars(
            query.order_by(DrawerSession.opened_at.desc(), DrawerSession.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return DrawerPage(
        items=await _drawer_rows(session, drawers), total=total or 0, page=page, page_size=page_size
    )


async def drawer_detail(session: AsyncSession, actor: User, drawer_id: uuid.UUID) -> DrawerOut:
    drawer = await session.get(DrawerSession, drawer_id)
    if drawer is None or drawer.business_id != actor.business_id:
        raise AppError(404, "not_found", "Cash drawer not found.")
    row = (await _drawer_rows(session, [drawer]))[0]
    events = list(
        await session.scalars(
            select(DrawerEvent).where(DrawerEvent.session_id == drawer.id).order_by(DrawerEvent.created_at)
        )
    )
    names = await _names(session, {e.user_id for e in events} | {e.approved_by_id for e in events})
    row.events = [
        DrawerEventOut(
            id=e.id,
            kind=e.kind,
            amount=e.amount,
            expected=e.expected,
            note=e.note,
            user_name=names.get(e.user_id) if e.user_id else None,
            approved_by=names.get(e.approved_by_id) if e.approved_by_id else None,
            created_at=_as_utc(e.created_at),
        )
        for e in events
    ]
    return row


def _hours(entry: TimeEntry) -> Decimal | None:
    if entry.clock_out is None:
        return None
    seconds = (_as_utc(entry.clock_out) - _as_utc(entry.clock_in)).total_seconds()
    return (Decimal(seconds) / Decimal(3600)).quantize(CENT)


async def list_time_entries(
    session: AsyncSession,
    actor: User,
    *,
    user_id: uuid.UUID | None,
    branch_id: uuid.UUID | None,
    date_from: date | None,
    date_to: date | None,
) -> TimeEntryPage:
    query: Select[TimeEntry] = select(TimeEntry).where(TimeEntry.business_id == actor.business_id)
    if user_id:
        query = query.where(TimeEntry.user_id == user_id)
    if branch_id:
        query = query.where(TimeEntry.branch_id == branch_id)
    if date_from:
        query = query.where(
            TimeEntry.clock_in >= await _day_bounds(session, actor.business_id, date_from, False)
        )
    if date_to:
        query = query.where(TimeEntry.clock_in < await _day_bounds(session, actor.business_id, date_to, True))
    entries = list(await session.scalars(query.order_by(TimeEntry.clock_in.desc()).limit(5000)))
    names = await _names(session, {e.user_id for e in entries})
    branches = {
        i: n
        for i, n in await session.execute(
            select(Branch.id, Branch.name).where(Branch.id.in_({e.branch_id for e in entries}))
        )
    }
    from app.modules.staff.models import Job

    show_pay = await can(session, actor, "pay.view")
    job_ids = {e.job_id for e in entries if e.job_id}
    job_names = (
        dict((await session.execute(select(Job.id, Job.name).where(Job.id.in_(job_ids)))).all())
        if job_ids
        else {}
    )
    items = [
        TimeEntryOut(
            id=e.id,
            user_id=e.user_id,
            user_name=names.get(e.user_id, ""),
            branch_id=e.branch_id,
            branch_name=branches.get(e.branch_id, ""),
            clock_in=_as_utc(e.clock_in),
            clock_out=_as_utc(e.clock_out) if e.clock_out else None,
            hours=_hours(e),
            note=e.note,
            edited=e.edited_by_id is not None,
            job_name=job_names.get(e.job_id) if e.job_id else None,
            hourly_rate=e.hourly_rate if show_pay else None,
            pay=_pay(e) if show_pay else None,
        )
        for e in entries
    ]
    total = sum((i.hours or Decimal(0) for i in items), Decimal(0))
    total_pay = sum((i.pay or Decimal(0) for i in items), Decimal(0)) if show_pay else None
    return TimeEntryPage(items=items, total_hours=total, total_pay=total_pay)


def _pay(entry: TimeEntry) -> Decimal | None:
    hours = _hours(entry)
    if hours is None or entry.hourly_rate is None:
        return None
    return (hours * entry.hourly_rate).quantize(CENT)


async def _entry(session: AsyncSession, actor: User, entry_id: uuid.UUID) -> TimeEntry:
    entry = await session.get(TimeEntry, entry_id)
    if entry is None or entry.business_id != actor.business_id:
        raise AppError(404, "not_found", "Time entry not found.")
    return entry


async def update_time_entry(
    session: AsyncSession, actor: User, entry_id: uuid.UUID, data: TimeEntryUpdate
) -> None:
    """A manager fixes a forgotten clock-out or a wrong time; the entry is marked as edited."""
    entry = await _entry(session, actor, entry_id)
    if data.clock_out is None and entry.clock_out is not None:
        raise AppError(422, "bad_time", "Give a clock-out time.")
    clock_in = _as_utc(data.clock_in)
    if clock_in > datetime.now(UTC):
        raise AppError(422, "bad_time", "Clock-in can't be in the future.")
    if data.clock_out is not None:
        clock_out = _as_utc(data.clock_out)
        if clock_out <= clock_in:
            raise AppError(422, "bad_time", "Clock-out must be after clock-in.")
        if clock_out - clock_in > MAX_SHIFT:
            raise AppError(422, "bad_time", "A shift can't be longer than 24 hours.")
        if clock_out > datetime.now(UTC):
            raise AppError(422, "bad_time", "Clock-out can't be in the future.")
        entry.clock_out = clock_out
        entry.open_user_id = None
    entry.clock_in = clock_in
    entry.note = (data.note or "").strip() or None
    entry.edited_by_id = actor.id
    await session.commit()


async def delete_time_entry(session: AsyncSession, actor: User, entry_id: uuid.UUID) -> None:
    await session.delete(await _entry(session, actor, entry_id))
    await session.commit()
