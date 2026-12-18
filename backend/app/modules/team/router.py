"""User management for a shop: its people and its own roles."""

import uuid
from typing import Annotated

from fastapi import APIRouter, status

from app.core.errors import AppError
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.models import User
from app.modules.team import service
from app.modules.team.permissions import ACTION_LABELS, HINTS, MODULES, allowed, can
from app.modules.team.schemas import (
    PermissionModule,
    PersonRef,
    RoleIn,
    RoleOut,
    RoleUpdate,
    UserIn,
    UserRow,
    UserUpdate,
)

router = APIRouter(prefix="/team", tags=["team"])

ViewUsers = Annotated[User, allowed("users.view")]
AddUser = Annotated[User, allowed("users.add")]
EditUser = Annotated[User, allowed("users.edit")]
DeleteUser = Annotated[User, allowed("users.delete")]
AddRole = Annotated[User, allowed("roles.add")]
EditRole = Annotated[User, allowed("roles.edit")]
DeleteRole = Annotated[User, allowed("roles.delete")]


@router.get("/permissions", response_model=list[PermissionModule])
async def permission_list(_: CurrentUser) -> list[PermissionModule]:
    """Every permission a role can have, grouped by module."""
    return [
        PermissionModule(
            key=k,
            label=label,
            actions=actions,
            labels={a: ACTION_LABELS.get(a, a.title()) for a in actions},
            hint=HINTS.get(k),
        )
        for k, (label, actions) in MODULES.items()
    ]


@router.get("/roles", response_model=list[RoleOut])
async def roles(user: CurrentUser, session: SessionDep) -> list[RoleOut]:
    """Needs roles.view, or users.view (the user form picks a role)."""
    if not (await can(session, user, "roles.view") or await can(session, user, "users.view")):
        raise AppError(403, "forbidden", "You don't have permission to do this.")
    return await service.list_roles(session, user)


@router.post("/roles", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
async def create_role(data: RoleIn, user: AddRole, session: SessionDep) -> RoleOut:
    role = await service.create_role(session, user, data)
    return RoleOut(
        id=role.id, name=role.name, permissions=role.permissions, pin_login=role.pin_login, users=0
    )


@router.patch("/roles/{role_id}", response_model=RoleOut)
async def update_role(role_id: uuid.UUID, data: RoleUpdate, user: EditRole, session: SessionDep) -> RoleOut:
    await service.update_role(session, user, role_id, data)
    return next(r for r in await service.list_roles(session, user) if r.id == role_id)


@router.delete("/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(role_id: uuid.UUID, user: DeleteRole, session: SessionDep) -> None:
    await service.delete_role(session, user, role_id)


@router.get("/users", response_model=list[UserRow])
async def users(user: ViewUsers, session: SessionDep) -> list[UserRow]:
    """Owner first, then active people, by name."""
    return await service.list_users(session, user)


@router.get("/admins", response_model=list[PersonRef])
async def admins(user: ViewUsers, session: SessionDep) -> list[PersonRef]:
    """People a PIN user can be assigned to (they log in with a password)."""
    return await service.admin_choices(session, user)


@router.post("/users", response_model=UserRow, status_code=status.HTTP_201_CREATED)
async def create_user(data: UserIn, user: AddUser, session: SessionDep) -> UserRow:
    return await service.create_user(session, user, data)


@router.patch("/users/{user_id}", response_model=UserRow)
async def update_user(
    user_id: uuid.UUID, data: UserUpdate, user: CurrentUser, session: SessionDep
) -> UserRow:
    """users.edit, or anyone for their own account (name, contact, password, PIN)."""
    if not await can(session, user, "users.edit"):
        own_fields = {"name", "email", "phone", "password", "pin", "remove_pin"}
        if user_id != user.id or not data.model_fields_set <= own_fields:
            raise AppError(403, "forbidden", "You don't have permission to do this.")
    return await service.update_user(session, user, user_id, data)


@router.post("/users/{user_id}/reset-two-step", response_model=UserRow)
async def reset_two_step(user_id: uuid.UUID, user: EditUser, session: SessionDep) -> UserRow:
    """Turn off a staff member's two-step login when they lost their phone; they are signed out."""
    return await service.reset_two_step(session, user, user_id)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: uuid.UUID, user: DeleteUser, session: SessionDep) -> None:
    await service.delete_user(session, user, user_id)
