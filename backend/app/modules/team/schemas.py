"""Shop users and roles."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.phones import Phone
from app.modules.staff.jobs import PersonJob

USERNAME = r"^[A-Za-z0-9._-]+$"
PIN = r"^[0-9]{4}$"


class PermissionModule(BaseModel):
    key: str
    label: str
    actions: list[str]
    labels: dict[str, str] = {}  # action -> name shown on the Roles screen
    hint: str | None = None


class RoleIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    permissions: list[str] = Field(default_factory=list, max_length=200)
    pin_login: bool = False


class RoleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    permissions: list[str] | None = Field(default=None, max_length=200)
    pin_login: bool | None = None


class RoleOut(BaseModel):
    id: uuid.UUID
    name: str
    permissions: list[str]
    pin_login: bool
    users: int


class PersonRef(BaseModel):
    id: uuid.UUID
    name: str


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=USERNAME)
    name: str = Field(min_length=1, max_length=150)
    email: EmailStr | None = None
    phone: Phone = None
    role_id: uuid.UUID
    password: str | None = Field(default=None, min_length=8, max_length=128)
    pin: str | None = Field(default=None, pattern=PIN)
    commission_percent: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)
    admin_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    # Locations this person may work at; empty = every location.
    branch_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    # Where they normally work; later changes go through a transfer (kept as history).
    home_branch_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None


class UserUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=30, pattern=USERNAME)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    email: EmailStr | None = None
    phone: Phone = None
    role_id: uuid.UUID | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    pin: str | None = Field(default=None, pattern=PIN)
    remove_pin: bool = False
    commission_percent: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)
    admin_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)
    branch_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)
    is_active: bool | None = None


class UserRow(BaseModel):
    id: uuid.UUID
    username: str
    name: str
    email: str | None
    phone: str | None
    is_owner: bool
    role_id: uuid.UUID | None
    role_name: str
    pin_login: bool
    has_pin: bool
    two_step: bool = False
    commission_percent: Decimal | None
    admins: list[PersonRef]
    branch_ids: list[uuid.UUID] = []
    home_branch_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    department_name: str | None = None
    # Jobs they do (rates only for people with pay.view).
    jobs: list[PersonJob] = []
    is_active: bool
    last_login_at: datetime | None


class PinLogin(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"pin": "1234"}]})

    pin: str = Field(pattern=PIN)
    device_name: str | None = Field(default=None, max_length=100)
