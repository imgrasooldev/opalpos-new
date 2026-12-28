"""Shop users, the shop's own roles, and the 4-digit PIN switch on a shop device.

Rules:
- The owner may do everything and can't be edited by anyone else, deleted or given a role.
- Nobody can give a role (or a person) more permissions than they have themselves.
- A role with pin_login has no password login: its people come in with their PIN on a device
  that an "admin" (a password user) opened, and only if that admin is one of their assigned admins
  (or is the owner). Anyone with a PIN, the admin included, can switch back in with their own PIN.
- A paired register needs nobody's password: everyone who works at its location comes in with their
  PIN (device_pin_target). Not the owner: 4 digits are too weak for the account that may do everything.
"""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import throttle
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import hash_password
from app.modules.auth.models import RefreshToken, Role, User
from app.modules.billing.service import check_limit
from app.modules.business.models import Branch
from app.modules.notifications.models import Notification
from app.modules.registers.models import Register, UserBranch
from app.modules.registers.pin_locks import count_register_pin, pin_subject
from app.modules.registers.service import branch_ids_for, set_user_branches, works_at
from app.modules.staff.jobs import forget_person, jobs_of
from app.modules.staff.models import Department, StaffMove
from app.modules.staff.service import department_staff_of
from app.modules.support.models import Ticket, TicketMessage
from app.modules.team.models import BusinessRole, UserAdmin
from app.modules.team.permissions import ALL_PERMISSIONS, PIN_SESSION_KEY, can, permissions_of
from app.modules.team.schemas import PersonRef, RoleIn, RoleOut, RoleUpdate, UserIn, UserRow, UserUpdate

PIN_MAX_FAILURES = 5
PIN_LOCK_MINUTES = 5


def pin_digest(business_id: uuid.UUID, pin: str) -> str:
    """Same PIN in the same shop gives the same digest, so it can be looked up and kept unique."""
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, f"pin:{business_id}:{pin}".encode(), hashlib.sha256).hexdigest()


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


# ---------- roles ----------


async def _role(session: AsyncSession, actor: User, role_id: uuid.UUID) -> BusinessRole:
    role = await session.get(BusinessRole, role_id)
    if role is None or role.business_id != actor.business_id:
        raise AppError(404, "not_found", "Role not found.")
    return role


async def _check_grant(session: AsyncSession, actor: User, permissions: list[str]) -> list[str]:
    unknown = [p for p in permissions if p not in ALL_PERMISSIONS]
    if unknown:
        raise AppError(422, "unknown_permission", f"Unknown permission: {unknown[0]}.")
    mine = set(await permissions_of(session, actor))
    if not set(permissions) <= mine:
        raise AppError(403, "forbidden", "You can't give permissions you don't have yourself.")
    return [p for p in ALL_PERMISSIONS if p in permissions]  # catalogue order, no repeats


async def _check_role_name(
    session: AsyncSession, actor: User, name: str, skip: uuid.UUID | None = None
) -> str:
    name = name.strip()
    query = select(BusinessRole.id).where(
        BusinessRole.business_id == actor.business_id, func.lower(BusinessRole.name) == name.lower()
    )
    if skip:
        query = query.where(BusinessRole.id != skip)
    if name.lower() == "owner" or await session.scalar(query):
        raise AppError(409, "role_exists", "A role with this name already exists.")
    return name


async def list_roles(session: AsyncSession, actor: User) -> list[RoleOut]:
    roles = (
        await session.scalars(
            select(BusinessRole)
            .where(BusinessRole.business_id == actor.business_id)
            .order_by(BusinessRole.name)
        )
    ).all()
    counts = dict(
        (
            await session.execute(
                select(User.role_id, func.count(User.id))
                .where(User.business_id == actor.business_id, User.role_id.is_not(None))
                .group_by(User.role_id)
            )
        ).all()
    )
    return [
        RoleOut(
            id=r.id, name=r.name, permissions=r.permissions, pin_login=r.pin_login, users=counts.get(r.id, 0)
        )
        for r in roles
    ]


async def create_role(session: AsyncSession, actor: User, data: RoleIn) -> BusinessRole:
    role = BusinessRole(
        business_id=actor.business_id,
        name=await _check_role_name(session, actor, data.name),
        permissions=await _check_grant(session, actor, data.permissions),
        pin_login=data.pin_login,
    )
    session.add(role)
    await session.commit()
    return role


async def update_role(
    session: AsyncSession, actor: User, role_id: uuid.UUID, data: RoleUpdate
) -> BusinessRole:
    role = await _role(session, actor, role_id)
    if actor.role_id == role.id:
        raise AppError(403, "own_role", "You can't change your own role.")
    if data.name is not None:
        role.name = await _check_role_name(session, actor, data.name, skip=role.id)
    if data.permissions is not None:
        # Keeping what the actor can't see is fine; adding it is not.
        await _check_grant(session, actor, [p for p in data.permissions if p not in role.permissions])
        role.permissions = [p for p in ALL_PERMISSIONS if p in data.permissions]
    if data.pin_login is not None and data.pin_login != role.pin_login:
        if not data.pin_login:
            _needs_password_login(session)
        members = (await session.scalars(select(User).where(User.role_id == role.id))).all()
        if data.pin_login and any(m.pin_hash is None for m in members):
            raise AppError(
                409, "pin_missing", "Give every person in this role a PIN first, then switch it to PIN login."
            )
        role.pin_login = data.pin_login
        for member in members:
            member.role = Role.Cashier if role.pin_login else Role.Manager
            if role.pin_login:
                await _sign_out(session, member)
    await session.commit()
    return role


async def delete_role(session: AsyncSession, actor: User, role_id: uuid.UUID) -> None:
    role = await _role(session, actor, role_id)
    if await session.scalar(select(func.count(User.id)).where(User.role_id == role.id)):
        raise AppError(409, "role_in_use", "People still have this role. Give them another role first.")
    await session.delete(role)
    await session.commit()


# ---------- users ----------


async def _admins_of(session: AsyncSession, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[PersonRef]]:
    if not user_ids:
        return {}
    rows = await session.execute(
        select(UserAdmin.user_id, User.id, User.name)
        .join(User, User.id == UserAdmin.admin_id)
        .where(UserAdmin.user_id.in_(user_ids))
        .order_by(User.name)
    )
    found: dict[uuid.UUID, list[PersonRef]] = {}
    for user_id, admin_id, admin_name in rows.all():
        found.setdefault(user_id, []).append(PersonRef(id=admin_id, name=admin_name))
    return found


async def list_users(session: AsyncSession, actor: User) -> list[UserRow]:
    users = (
        await session.scalars(
            select(User)
            .where(User.business_id == actor.business_id)
            .order_by(User.role != Role.Owner, User.is_active.desc(), User.name)
        )
    ).all()
    roles = {
        r.id: r
        for r in await session.scalars(
            select(BusinessRole).where(BusinessRole.business_id == actor.business_id)
        )
    }
    admins = await _admins_of(session, [u.id for u in users])
    places = await branch_ids_for(session, [u.id for u in users])
    departments = await _department_names(session, actor.business_id)
    work = await jobs_of(session, actor, [u.id for u in users])
    rows = [
        _row(
            u,
            roles.get(u.role_id) if u.role_id else None,
            admins.get(u.id, []),
            places.get(u.id, []),
            departments,
        )
        for u in users
    ]
    for row in rows:
        row.jobs = work.get(row.id, [])
    return rows


async def _department_names(session: AsyncSession, business_id: uuid.UUID) -> dict[uuid.UUID, str]:
    rows = await session.execute(
        select(Department.id, Department.name).where(Department.business_id == business_id)
    )
    return {i: n for i, n in rows.all()}


async def _one_row(session: AsyncSession, actor: User, user: User, role: BusinessRole | None) -> UserRow:
    admins = (await _admins_of(session, [user.id])).get(user.id, [])
    places = (await branch_ids_for(session, [user.id])).get(user.id, [])
    row = _row(user, role, admins, places, await _department_names(session, user.business_id))
    row.jobs = (await jobs_of(session, actor, [user.id])).get(user.id, [])
    return row


def _row(
    user: User,
    role: BusinessRole | None,
    admins: list[PersonRef],
    branch_ids: list[uuid.UUID],
    departments: dict[uuid.UUID, str],
) -> UserRow:
    owner = user.role == Role.Owner
    return UserRow(
        id=user.id,
        username=user.username,
        name=user.name,
        email=user.email,
        phone=user.phone,
        is_owner=owner,
        role_id=None if owner else user.role_id,
        role_name="Owner" if owner else (role.name if role else user.role.value.title()),
        pin_login=bool(role and role.pin_login) if not owner else False,
        has_pin=user.pin_hash is not None,
        two_step=user.totp_enabled,
        commission_percent=user.commission_percent,
        admins=admins,
        branch_ids=[] if owner else sorted(branch_ids, key=str),
        home_branch_id=user.home_branch_id,
        department_id=user.department_id,
        department_name=departments.get(user.department_id) if user.department_id else None,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
    )


async def admin_choices(session: AsyncSession, actor: User) -> list[PersonRef]:
    """People who log in with a password: a PIN user can be assigned to them."""
    rows = await session.execute(
        select(User.id, User.name)
        .outerjoin(BusinessRole, BusinessRole.id == User.role_id)
        .where(
            User.business_id == actor.business_id,
            User.is_active,
            or_(User.role == Role.Owner, BusinessRole.pin_login.is_(False), User.role_id.is_(None)),
            User.role != Role.Cashier,
        )
        .order_by(User.name)
    )
    return [PersonRef(id=i, name=n) for i, n in rows.all()]


async def _user(session: AsyncSession, actor: User, user_id: uuid.UUID) -> User:
    user = await session.get(User, user_id)
    if user is None or user.business_id != actor.business_id:
        raise AppError(404, "not_found", "User not found.")
    return user


async def _check_unique(
    session: AsyncSession,
    *,
    username: str | None,
    email: str | None,
    phone: str | None,
    skip: uuid.UUID | None,
) -> None:
    for column, value, code, message in (
        (User.username, username, "username_taken", "This username is already taken."),
        (User.email, email, "email_taken", "Another account already uses this email."),
        (User.phone, phone, "phone_taken", "Another account already uses this phone number."),
    ):
        if value is None:
            continue
        query = select(User.id).where(column == value)
        if skip:
            query = query.where(User.id != skip)
        if await session.scalar(query):
            raise AppError(409, code, message)


async def _count_new_pin(session: AsyncSession, actor: User) -> None:
    """Before anything is changed: this commits. The owner, in with their password, is free to set any."""
    if actor.role != Role.Owner or session.info.get(PIN_SESSION_KEY):
        await throttle.attempt(session, throttle.PIN_SET, str(actor.id))


async def _end_pin_sessions(session: AsyncSession, user: User, *, everything: bool) -> None:
    """A new PIN ends what the old one opened, at once. everything: also their password log-ins."""
    open_ones = [RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)]
    if not everything:
        open_ones.append(or_(RefreshToken.device_hash.is_not(None), RefreshToken.via_user_id.is_not(None)))
    await session.execute(update(RefreshToken).where(*open_ones).values(revoked_at=datetime.now(UTC)))
    user.token_version += 1  # access tokens still open: a password log-in gets a fresh one by itself


async def _set_pin(session: AsyncSession, user: User, pin: str) -> None:
    digest = pin_digest(user.business_id, pin)
    taken = await session.scalar(
        select(User.id).where(
            User.business_id == user.business_id, User.pin_hash == digest, User.id != user.id
        )
    )
    if taken:
        raise AppError(409, "pin_taken", "Someone else in your shop already uses this PIN. Pick another.")
    user.pin_hash = digest


async def _set_admins(session: AsyncSession, actor: User, user: User, admin_ids: list[uuid.UUID]) -> None:
    allowed = {a.id for a in await admin_choices(session, actor)}
    wanted = set(admin_ids) - {user.id}
    if not wanted <= allowed:
        raise AppError(
            422, "bad_admin", "An assigned admin must be an active person who logs in with a password."
        )
    await session.execute(delete(UserAdmin).where(UserAdmin.user_id == user.id))
    for admin_id in wanted:
        session.add(UserAdmin(user_id=user.id, admin_id=admin_id))


async def _sign_out(session: AsyncSession, user: User) -> None:
    await session.execute(
        update(RefreshToken)
        .where(
            or_(RefreshToken.user_id == user.id, RefreshToken.via_user_id == user.id),
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )


def _needs_password_login(session: AsyncSession) -> None:
    """Whoever saw a manager's 4-digit PIN must not get a way in from anywhere with it: no new password,
    log-in email or person with a password. All of that takes a log-in with their own password."""
    if session.info.get(PIN_SESSION_KEY):
        raise AppError(403, "own_login", "Log in with your password to do this.")


async def create_user(session: AsyncSession, actor: User, data: UserIn) -> UserRow:
    role = await _role(session, actor, data.role_id)
    await _check_grant(session, actor, role.permissions)
    if data.password or not role.pin_login:
        _needs_password_login(session)
    username = data.username.lower()
    email = data.email.lower() if data.email else None
    phone = data.phone.strip() if data.phone else None
    await _check_unique(session, username=username, email=email, phone=phone, skip=None)
    if not data.pin:
        raise AppError(422, "pin_required", "Everyone needs a 4-digit PIN to switch in on a shop device.")
    if not role.pin_login and not data.password:
        raise AppError(422, "password_required", "People in this role log in with a password. Give them one.")
    await check_limit(session, actor.business_id, "users")
    await _count_new_pin(session, actor)
    user = User(
        business_id=actor.business_id,
        username=username,
        name=data.name.strip(),
        email=email,
        phone=phone,
        # PIN-only people get a random password nobody knows; login refuses them anyway.
        password_hash=hash_password(data.password or secrets.token_urlsafe(32)),
        role=Role.Cashier if role.pin_login else Role.Manager,
        role_id=role.id,
        commission_percent=data.commission_percent,
    )
    session.add(user)
    await session.flush()
    if data.pin:
        await _set_pin(session, user, data.pin)
    await _set_admins(session, actor, user, data.admin_ids)
    await set_user_branches(session, actor.business_id, user, data.branch_ids)
    if data.home_branch_id:
        await _place(session, actor, user, data)
    await session.commit()
    return await _one_row(session, actor, user, role)


async def _place(session: AsyncSession, actor: User, user: User, data: UserIn) -> None:
    """A new person's home location and department, recorded as the first line of their history."""
    from app.modules.staff.service import today_for

    assert data.home_branch_id is not None
    if data.branch_ids and data.home_branch_id not in data.branch_ids:
        raise AppError(422, "bad_home", "Their home location must be one of the locations they work at.")
    branch = await session.get(Branch, data.home_branch_id)
    if branch is None or branch.business_id != actor.business_id:
        raise AppError(422, "bad_branch", "Pick one of your locations.")
    if data.department_id:
        department = await session.get(Department, data.department_id)
        if department is None or department.branch_id != branch.id or not department.is_active:
            raise AppError(422, "bad_department", "Pick an open department of their home location.")
    user.home_branch_id = branch.id
    user.department_id = data.department_id
    session.add(
        StaffMove(
            business_id=actor.business_id,
            user_id=user.id,
            to_branch_id=branch.id,
            to_department_id=data.department_id,
            effective_on=await today_for(session, actor.business_id),
            status="done",
            reason="Joined the team",
            by_id=actor.id,
            applied_at=datetime.now(UTC),
        )
    )


async def reset_two_step(session: AsyncSession, actor: User, user_id: uuid.UUID) -> UserRow:
    """Turn off a staff member's two-step login (lost phone). The owner's is reset by OpalPOS support."""
    from app.modules.auth import two_step

    user = await _user(session, actor, user_id)
    if user.role == Role.Owner:
        raise AppError(403, "forbidden", "The owner's two-step login can only be reset by OpalPOS support.")
    if user.id == actor.id:
        raise AppError(403, "own_account", "Turn your own off in Your account.")
    _needs_password_login(session)
    if user.role_id:
        current = await session.get(BusinessRole, user.role_id)
        await _check_grant(session, actor, current.permissions if current else [])
    await two_step.reset(session, user)
    await session.commit()
    role = await session.get(BusinessRole, user.role_id) if user.role_id else None
    return await _one_row(session, actor, user, role)


async def update_user(session: AsyncSession, actor: User, user_id: uuid.UUID, data: UserUpdate) -> UserRow:
    user = await _user(session, actor, user_id)
    fields = data.model_fields_set
    owner = user.role == Role.Owner
    if owner and actor.id != user.id:
        raise AppError(403, "forbidden", "Only the owner can change the owner's account.")
    if user.role_id and user.id != actor.id:
        current = await session.get(BusinessRole, user.role_id)
        await _check_grant(session, actor, current.permissions if current else [])
    if user.id == actor.id and (
        ("role_id" in fields and data.role_id != user.role_id) or data.is_active is False
    ):
        raise AppError(403, "own_account", "You can't change your own role or turn off your own account.")
    if owner and ({"role_id", "admin_ids", "is_active"} & fields or data.branch_ids):
        raise AppError(403, "forbidden", "The owner has no role and can't be turned off.")
    # "Forgot password" goes to the email, so it counts as the password.
    new_email = "email" in fields and (data.email or "").lower() != (user.email or "")
    if data.password or (new_email and not await is_pin_only(session, user)):
        _needs_password_login(session)
    if data.pin:
        # Else a cashier could try PINs until one is "taken", and use it.
        if session.info.get(PIN_SESSION_KEY) and not await can(session, actor, "users.edit"):
            raise AppError(403, "pin_by_manager", "Ask the owner or a manager to change your PIN.")
        await _count_new_pin(session, actor)
    old_pin = user.pin_hash

    await _check_unique(
        session,
        username=data.username.lower() if data.username else None,
        email=data.email.lower() if data.email else None,
        phone=data.phone.strip() if data.phone else None,
        skip=user.id,
    )
    if data.username:
        user.username = data.username.lower()
    if data.name:
        user.name = data.name.strip()
    if "email" in fields:
        user.email = data.email.lower() if data.email else None
    if "phone" in fields:
        user.phone = data.phone.strip() if data.phone else None
    if "commission_percent" in fields:
        user.commission_percent = data.commission_percent

    role = await session.get(BusinessRole, user.role_id) if user.role_id else None
    if data.role_id is not None and data.role_id != user.role_id:
        role = await _role(session, actor, data.role_id)
        await _check_grant(session, actor, role.permissions)
        if not role.pin_login:
            _needs_password_login(session)
        user.role_id = role.id
        user.role = Role.Cashier if role.pin_login else Role.Manager
        await _sign_out(session, user)
    if data.remove_pin:
        if not owner:
            raise AppError(422, "pin_required", "Everyone needs a 4-digit PIN. Give them a new one instead.")
        user.pin_hash = None
    if data.pin:
        await _set_pin(session, user, data.pin)
    if old_pin and user.pin_hash != old_pin:
        await _end_pin_sessions(session, user, everything=user.id != actor.id)
    if role and role.pin_login and user.pin_hash is None:
        raise AppError(422, "pin_required", "People in this role log in with a PIN. Give them a 4-digit PIN.")
    if data.password:
        user.password_hash = hash_password(data.password)
        if user.id != actor.id:
            await _sign_out(session, user)
    if data.admin_ids is not None:
        await _set_admins(session, actor, user, data.admin_ids)
    if data.branch_ids is not None and not owner:
        await set_user_branches(session, actor.business_id, user, data.branch_ids)
    if data.is_active is not None and data.is_active != user.is_active:
        if data.is_active:
            await check_limit(session, actor.business_id, "users")
        else:
            await _sign_out(session, user)
        user.is_active = data.is_active
    await session.commit()
    return await _one_row(session, actor, user, role)


async def delete_user(session: AsyncSession, actor: User, user_id: uuid.UUID) -> None:
    user = await _user(session, actor, user_id)
    if user.role == Role.Owner or user.id == actor.id:
        raise AppError(403, "forbidden", "The owner and your own account can't be deleted.")
    if user.role_id:
        role = await session.get(BusinessRole, user.role_id)
        await _check_grant(session, actor, role.permissions if role else [])
    # Explicit, so it works the same without database foreign keys (SQLite tests).
    await session.execute(
        delete(UserAdmin).where(or_(UserAdmin.user_id == user.id, UserAdmin.admin_id == user.id))
    )
    await session.execute(
        delete(RefreshToken).where(or_(RefreshToken.user_id == user.id, RefreshToken.via_user_id == user.id))
    )
    await session.execute(delete(UserBranch).where(UserBranch.user_id == user.id))
    await session.execute(delete(StaffMove).where(StaffMove.user_id == user.id))
    await forget_person(session, user.id)
    await session.execute(update(StaffMove).where(StaffMove.by_id == user.id).values(by_id=None))
    await session.execute(update(Department).where(Department.manager_id == user.id).values(manager_id=None))
    await session.execute(delete(Notification).where(Notification.user_id == user.id))
    await session.execute(update(Ticket).where(Ticket.created_by_id == user.id).values(created_by_id=None))
    await session.execute(update(TicketMessage).where(TicketMessage.user_id == user.id).values(user_id=None))
    await session.delete(user)
    await session.commit()


# ---------- PIN ----------


async def is_pin_only(session: AsyncSession, user: User) -> bool:
    if user.role == Role.Owner:
        return False
    if user.role_id is None:
        return user.role == Role.Cashier
    role = await session.get(BusinessRole, user.role_id)
    return bool(role and role.pin_login)


async def pin_target(
    session: AsyncSession, current: User, via_id: uuid.UUID | None, pin: str
) -> tuple[User, User]:
    """Who this PIN lets in on this device. Returns (person, device admin)."""
    admin = await session.get(User, via_id) if via_id else current
    if admin is None or not admin.is_active or admin.business_id != current.business_id:
        raise AppError(401, "invalid_token", "Please log in.")
    # Counted before the PIN is checked (atomic, so a burst of requests can't slip past):
    # 5 wrong in 15 minutes lock this device's PIN pad, 15 in a day need a password log-in.
    await throttle.attempt(session, throttle.PIN_DAY, str(admin.id))
    await throttle.attempt(session, throttle.PIN, str(admin.id))
    person = await session.scalar(
        select(User).where(
            User.business_id == admin.business_id,
            User.pin_hash == pin_digest(admin.business_id, pin),
            User.is_active,
        )
    )
    allowed = person is not None and (
        person.id == admin.id
        or admin.role == Role.Owner
        or await session.scalar(
            select(UserAdmin.user_id).where(UserAdmin.user_id == person.id, UserAdmin.admin_id == admin.id)
        )
        is not None
        # A department's manager can let that department's staff switch in on their device.
        or await department_staff_of(session, admin.id, person)
    )
    if person is None or not allowed:
        raise AppError(400, "invalid_pin", "Wrong PIN, or this person can't use this device.")
    await throttle.clear(session, throttle.PIN, str(admin.id))
    await throttle.forgive(session, throttle.PIN_DAY, str(admin.id))
    return person, admin


async def device_pin_target(session: AsyncSession, register: Register, pin: str) -> User:
    """Who this PIN lets in on a register that was set up with an activation code: anyone who works there.
    The owner gets the counter only (permissions.OWNER_ON_REGISTER)."""
    subject = pin_subject(register.id)
    await count_register_pin(session, register, throttle.REGISTER_PIN_DAY, subject)
    person: User | None = await session.scalar(
        select(User).where(
            User.business_id == register.business_id,
            User.pin_hash == pin_digest(register.business_id, pin),
            User.is_active,
        )
    )
    if person is None or not await works_at(session, person, register.branch_id):
        raise AppError(400, "invalid_pin", "Wrong PIN, or this person can't use this register.")
    await throttle.clear(session, throttle.PIN, subject)
    await throttle.forgive(session, throttle.REGISTER_PIN_DAY, subject)
    return person
