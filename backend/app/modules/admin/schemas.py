import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AdminTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class AdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str


class DayCount(BaseModel):
    day: date
    count: int


class PlatformStats(BaseModel):
    businesses_total: int
    businesses_active: int
    businesses_suspended: int
    users_total: int
    new_businesses_7d: int
    new_businesses_30d: int
    signups_last_14_days: list[DayCount]


class BusinessRow(BaseModel):
    id: uuid.UUID
    name: str
    email: str | None
    phone: str | None
    owner_name: str | None
    owner_username: str | None
    users_count: int
    branches_count: int
    is_active: bool
    created_at: datetime


class BusinessPage(BaseModel):
    items: list[BusinessRow]
    total: int
    page: int
    page_size: int


class BusinessUpdate(BaseModel):
    is_active: bool
