"""Departments inside a location, and transfers of staff between locations and departments.

Like Square, Toast and Clover, a person works at one or more locations (user_branches); here they
also have a home location and, optionally, a department. A transfer changes those, keeps a record
(who, from where, to where, when, why) and can wait for a later date. Past shifts keep the place
they were worked at, so reports don't change after a transfer.
"""

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.periods import zone
from app.modules.auth.models import Role, User
from app.modules.business.models import Branch, Business
from app.modules.registers.models import Register, TimeEntry, UserBranch
from app.modules.staff.models import Department, StaffMove
from app.modules.staff.schemas import DepartmentIn, DepartmentOut, DepartmentUpdate, MoveOut, TransferIn

MAX_DEPARTMENTS = 50
MAX_AHEAD_DAYS = 365


async def today_for(session: AsyncSession, business_id: uuid.UUID) -> date:
    tz = await session.scalar(select(Business.timezone).where(Business.id == business_id))
    return datetime.now(zone(tz)).date()


# ---------- departments ----------


async def _branch(session: AsyncSession, business_id: uuid.UUID, branch_id: uuid.UUID) -> Branch:
    branch = await session.get(Branch, branch_id)
    if branch is None or branch.business_id != business_id:
        raise AppError(422, "bad_branch", "Pick one of your locations.")
    return branch


async def _department(session: AsyncSession, business_id: uuid.UUID, department_id: uuid.UUID) -> Department:
    found = await session.get(Department, department_id)
    if found is None or found.business_id != business_id:
        raise AppError(404, "not_found", "Department not found.")
    return found


async def _check_manager(
    session: AsyncSession, business_id: uuid.UUID, manager_id: uuid.UUID, branch_id: uuid.UUID
) -> None:
    from app.modules.registers.service import works_at
    from app.modules.team.service import is_pin_only

    person = await session.get(User, manager_id)
    if person is None or person.business_id != business_id or not person.is_active:
        raise AppError(422, "bad_manager", "Pick an active person from your team as the manager.")
    if await is_pin_only(session, person):
        raise AppError(
            422, "bad_manager", "A manager needs a role that logs in with a password, not a PIN-only role."
        )
    if not await works_at(session, person, branch_id):
        raise AppError(
            422, "bad_manager", f"{person.name} doesn't work at this location. Give them access first."
        )


async def _check_name(session: AsyncSession, branch_id: uuid.UUID, name: str, skip: uuid.UUID | None) -> None:
    query = select(Department.id).where(
        Department.branch_id == branch_id, func.lower(Department.name) == name.lower()
    )
    if skip:
        query = query.where(Department.id != skip)
    if await session.scalar(query):
        raise AppError(409, "name_taken", "This location already has a department with this name.")


async def _rows(session: AsyncSession, departments: list[Department]) -> list[DepartmentOut]:
    if not departments:
        return []
    ids = [d.id for d in departments]
    staff = dict(
        (
            await session.execute(
                select(User.department_id, func.count(User.id))
                .where(User.department_id.in_(ids), User.is_active)
                .group_by(User.department_id)
            )
        ).all()
    )
    registers = dict(
        (
            await session.execute(
                select(Register.department_id, func.count(Register.id))
                .where(Register.department_id.in_(ids))
                .group_by(Register.department_id)
            )
        ).all()
    )
    branches = dict(
        (
            await session.execute(
                select(Branch.id, Branch.name).where(Branch.id.in_({d.branch_id for d in departments}))
            )
        ).all()
    )
    manager_ids = {d.manager_id for d in departments if d.manager_id}
    managers = (
        dict((await session.execute(select(User.id, User.name).where(User.id.in_(manager_ids)))).all())
        if manager_ids
        else {}
    )
    return [
        DepartmentOut(
            id=d.id,
            branch_id=d.branch_id,
            branch_name=branches.get(d.branch_id, ""),
            name=d.name,
            manager_id=d.manager_id,
            manager_name=managers.get(d.manager_id) if d.manager_id else None,
            staff=staff.get(d.id, 0),
            registers=registers.get(d.id, 0),
            is_active=d.is_active,
        )
        for d in departments
    ]


async def list_departments(session: AsyncSession, actor: User) -> list[DepartmentOut]:
    rows = (
        await session.scalars(
            select(Department)
            .join(Branch, Branch.id == Department.branch_id)
            .where(Department.business_id == actor.business_id)
            .order_by(Branch.name, Department.is_active.desc(), Department.name)
        )
    ).all()
    return await _rows(session, list(rows))


async def create_department(session: AsyncSession, actor: User, data: DepartmentIn) -> DepartmentOut:
    branch = await _branch(session, actor.business_id, data.branch_id)
    name = data.name.strip()
    await _check_name(session, branch.id, name, None)
    count = await session.scalar(
        select(func.count(Department.id)).where(Department.business_id == actor.business_id)
    )
    if (count or 0) >= MAX_DEPARTMENTS:
        raise AppError(422, "too_many", f"A business can have up to {MAX_DEPARTMENTS} departments.")
    if data.manager_id:
        await _check_manager(session, actor.business_id, data.manager_id, branch.id)
    department = Department(
        business_id=actor.business_id, branch_id=branch.id, name=name, manager_id=data.manager_id
    )
    session.add(department)
    await session.commit()
    return (await _rows(session, [department]))[0]


async def update_department(
    session: AsyncSession, actor: User, department_id: uuid.UUID, data: DepartmentUpdate
) -> DepartmentOut:
    department = await _department(session, actor.business_id, department_id)
    fields = data.model_fields_set
    if data.name is not None:
        await _check_name(session, department.branch_id, data.name.strip(), department.id)
        department.name = data.name.strip()
    if "manager_id" in fields:
        if data.manager_id:
            await _check_manager(session, actor.business_id, data.manager_id, department.branch_id)
        department.manager_id = data.manager_id
    if data.is_active is not None:
        department.is_active = data.is_active
    await session.commit()
    return (await _rows(session, [department]))[0]


async def delete_department(session: AsyncSession, actor: User, department_id: uuid.UUID) -> None:
    department = await _department(session, actor.business_id, department_id)
    people = await session.scalar(select(func.count(User.id)).where(User.department_id == department.id))
    if people:
        raise AppError(
            409,
            "has_staff",
            "People still work in this department. Transfer them first, or turn the department off instead.",
        )
    scheduled = await session.scalar(
        select(StaffMove.id).where(
            StaffMove.to_department_id == department.id, StaffMove.status == "scheduled"
        )
    )
    if scheduled:
        raise AppError(409, "has_moves", "A transfer into this department is waiting. Cancel it first.")
    # Explicit, so it works the same without database foreign keys (SQLite tests).
    await session.execute(
        update(Register).where(Register.department_id == department.id).values(department_id=None)
    )
    await session.execute(
        update(TimeEntry).where(TimeEntry.department_id == department.id).values(department_id=None)
    )
    for column in (StaffMove.from_department_id, StaffMove.to_department_id):
        await session.execute(update(StaffMove).where(column == department.id).values({column.key: None}))
    await session.delete(department)
    await session.commit()


async def check_register_department(
    session: AsyncSession, business_id: uuid.UUID, branch_id: uuid.UUID, department_id: uuid.UUID
) -> None:
    department = await _department(session, business_id, department_id)
    if department.branch_id != branch_id:
        raise AppError(422, "bad_department", "Pick a department of this register's location.")
    if not department.is_active:
        raise AppError(422, "bad_department", "This department is turned off.")


# ---------- transfers ----------


async def _blocker(session: AsyncSession, user: User) -> str | None:
    """Why this person can't move right now, or None.

    Only an open shift: a cash drawer belongs to its register, not to who started it, so it
    stays open for the others working there (as in Square and Lightspeed)."""
    shift = await session.scalar(select(TimeEntry).where(TimeEntry.open_user_id == user.id))
    if shift is not None:
        return f"{user.name} is clocked in. Their transfer happens once they clock out."
    return None


async def _end_shift(session: AsyncSession, user: User, where: str) -> None:
    shift = await session.scalar(select(TimeEntry).where(TimeEntry.open_user_id == user.id))
    if shift is not None:
        shift.clock_out = datetime.now(UTC)
        shift.open_user_id = None
        note = f"Shift ended by a transfer to {where}."
        shift.note = f"{shift.note} {note}"[:200] if shift.note else note


async def _apply(session: AsyncSession, move: StaffMove, user: User) -> None:
    old_branch, old_department = user.home_branch_id, user.department_id
    user.home_branch_id = move.to_branch_id
    user.department_id = move.to_department_id
    current = set(await session.scalars(select(UserBranch.branch_id).where(UserBranch.user_id == user.id)))
    if move.keep_access:
        if current and move.to_branch_id not in current:
            session.add(UserBranch(user_id=user.id, branch_id=move.to_branch_id))
    else:
        await session.execute(delete(UserBranch).where(UserBranch.user_id == user.id))
        session.add(UserBranch(user_id=user.id, branch_id=move.to_branch_id))
        # No longer at the old location: they stop managing its departments.
        if old_branch and old_branch != move.to_branch_id:
            await session.execute(
                update(Department)
                .where(Department.manager_id == user.id, Department.branch_id != move.to_branch_id)
                .values(manager_id=None)
            )
    move.from_branch_id = move.from_branch_id or old_branch
    move.from_department_id = move.from_department_id or old_department
    move.status = "done"
    move.applied_at = datetime.now(UTC)
    move.held_reason = None


async def transfer(session: AsyncSession, actor: User, user_id: uuid.UUID, data: TransferIn) -> MoveOut:
    user = await session.get(User, user_id)
    if user is None or user.business_id != actor.business_id:
        raise AppError(404, "not_found", "User not found.")
    if user.role == Role.Owner:
        raise AppError(422, "owner", "The owner works at every location and can't be transferred.")
    if not user.is_active:
        raise AppError(422, "inactive", "Turn this person's account on before transferring them.")
    branch = await _branch(session, actor.business_id, data.branch_id)
    if not branch.is_active:
        raise AppError(422, "bad_branch", "This location is closed.")
    if data.department_id:
        department = await _department(session, actor.business_id, data.department_id)
        if department.branch_id != branch.id:
            raise AppError(422, "bad_department", "Pick a department of the new location.")
        if not department.is_active:
            raise AppError(422, "bad_department", "This department is turned off.")
    if user.home_branch_id == branch.id and user.department_id == data.department_id:
        raise AppError(422, "same_place", f"{user.name} already works there.")
    today = await today_for(session, actor.business_id)
    when = data.effective_on or today
    if when < today:
        raise AppError(422, "past_date", "Pick today or a later date.")
    if when > today + timedelta(days=MAX_AHEAD_DAYS):
        raise AppError(422, "too_far", "Pick a date within a year.")
    if await session.scalar(
        select(StaffMove.id).where(StaffMove.user_id == user.id, StaffMove.status == "scheduled")
    ):
        raise AppError(
            409, "already_scheduled", f"{user.name} already has a transfer waiting. Cancel it first."
        )
    move = StaffMove(
        business_id=actor.business_id,
        user_id=user.id,
        from_branch_id=user.home_branch_id,
        from_department_id=user.department_id,
        to_branch_id=branch.id,
        to_department_id=data.department_id,
        effective_on=when,
        keep_access=data.keep_access,
        reason=(data.reason or "").strip() or None,
        by_id=actor.id,
    )
    if when == today:
        clocked_in = await session.scalar(select(TimeEntry.id).where(TimeEntry.open_user_id == user.id))
        if clocked_in and not data.end_shift:
            raise AppError(
                409,
                "clocked_in",
                f"{user.name} is clocked in. Transferring now ends this shift; they clock in again at the new place.",
            )
        where = branch.name
        if data.department_id:
            dept = await session.get(Department, data.department_id)
            where = f"{dept.name}, {branch.name}" if dept else branch.name
        await _end_shift(session, user, where)
        session.add(move)
        await session.flush()
        await _apply(session, move, user)
    else:
        session.add(move)
    await session.commit()
    return (await _move_rows(session, [move]))[0]


async def cancel_move(session: AsyncSession, actor: User, move_id: uuid.UUID) -> MoveOut:
    move = await session.get(StaffMove, move_id)
    if move is None or move.business_id != actor.business_id:
        raise AppError(404, "not_found", "Transfer not found.")
    if move.status != "scheduled":
        raise AppError(409, "not_scheduled", "Only a transfer that is still waiting can be cancelled.")
    move.status = "cancelled"
    await session.commit()
    return (await _move_rows(session, [move]))[0]


async def _move_rows(session: AsyncSession, moves: list[StaffMove]) -> list[MoveOut]:
    if not moves:
        return []
    branch_ids = {m.to_branch_id for m in moves} | {m.from_branch_id for m in moves if m.from_branch_id}
    dept_ids = {m.to_department_id for m in moves if m.to_department_id} | {
        m.from_department_id for m in moves if m.from_department_id
    }
    people_ids = {m.user_id for m in moves} | {m.by_id for m in moves if m.by_id}
    branches = dict(
        (await session.execute(select(Branch.id, Branch.name).where(Branch.id.in_(branch_ids)))).all()
    )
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
    people = dict((await session.execute(select(User.id, User.name).where(User.id.in_(people_ids)))).all())

    def place(branch_id: uuid.UUID | None, department_id: uuid.UUID | None) -> str | None:
        if branch_id is None:
            return None
        name = branches.get(branch_id, "A deleted location")
        return f"{name} · {departments[department_id]}" if department_id in departments else name

    return [
        MoveOut(
            id=m.id,
            user_id=m.user_id,
            user_name=people.get(m.user_id, ""),
            from_place=place(m.from_branch_id, m.from_department_id),
            to_place=place(m.to_branch_id, m.to_department_id) or "",
            effective_on=m.effective_on,
            status=m.status,
            keep_access=m.keep_access,
            reason=m.reason,
            by_name=people.get(m.by_id) if m.by_id else None,
            created_at=m.created_at,
            applied_at=m.applied_at,
            held_reason=m.held_reason,
        )
        for m in moves
    ]


async def list_moves(session: AsyncSession, actor: User, user_id: uuid.UUID | None) -> list[MoveOut]:
    query = select(StaffMove).where(StaffMove.business_id == actor.business_id)
    if user_id:
        query = query.where(StaffMove.user_id == user_id)
    moves = (
        await session.scalars(
            query.order_by(StaffMove.effective_on.desc(), StaffMove.created_at.desc()).limit(200)
        )
    ).all()
    return await _move_rows(session, list(moves))


async def apply_due(session: AsyncSession) -> str:
    """Hourly: make scheduled transfers whose day has come. A busy person is retried next hour."""
    moves = (
        await session.scalars(
            select(StaffMove).where(
                StaffMove.status == "scheduled",
                StaffMove.effective_on <= datetime.now(UTC).date() + timedelta(days=1),
            )
        )
    ).all()
    done = held = 0
    for move in moves:
        if move.effective_on > await today_for(session, move.business_id):
            continue
        user = await session.get(User, move.user_id)
        branch = await session.get(Branch, move.to_branch_id)
        if user is None or not user.is_active or branch is None or not branch.is_active:
            move.status = "cancelled"
            move.held_reason = "The person or the location was turned off."
            continue
        blocker = await _blocker(session, user)
        if blocker:
            move.held_reason = blocker
            held += 1
            continue
        await _apply(session, move, user)
        done += 1
    await session.commit()
    return f"{done} transfer(s) made, {held} waiting"


async def department_staff_of(session: AsyncSession, manager_id: uuid.UUID, person: User) -> bool:
    """True when person works in a department this manager runs."""
    if person.department_id is None:
        return False
    return (
        await session.scalar(
            select(Department.id).where(
                Department.id == person.department_id, Department.manager_id == manager_id
            )
        )
        is not None
    )
