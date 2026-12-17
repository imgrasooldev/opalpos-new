import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field


class DepartmentIn(BaseModel):
    branch_id: uuid.UUID
    name: str = Field(min_length=1, max_length=60)
    manager_id: uuid.UUID | None = None


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    manager_id: uuid.UUID | None = None
    is_active: bool | None = None


class DepartmentOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    branch_name: str
    name: str
    manager_id: uuid.UUID | None
    manager_name: str | None
    staff: int
    registers: int
    is_active: bool


class TransferIn(BaseModel):
    branch_id: uuid.UUID
    department_id: uuid.UUID | None = None
    # Empty or today = now; a later date waits until that day (the shop's own time zone).
    effective_on: date | None = None
    keep_access: bool = False
    reason: str | None = Field(default=None, max_length=200)
    # Moving someone who is clocked in right now: True ends their shift at this moment (409
    # clocked_in without it). They clock in again at the new place, so each shift keeps its own
    # department and location. Their register's cash drawer stays open for the others on it.
    end_shift: bool = False


class MoveOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    user_name: str
    from_place: str | None
    to_place: str
    effective_on: date
    status: str
    keep_access: bool
    reason: str | None
    by_name: str | None
    created_at: datetime
    applied_at: datetime | None
    held_reason: str | None
