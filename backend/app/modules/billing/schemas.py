import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

StatusName = Literal["trialing", "active", "past_due", "expired", "canceled"]


class PlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    description: str | None
    price_monthly_cents: int
    max_branches: int | None
    max_users: int | None
    max_products: int | None
    is_public: bool
    is_active: bool
    sort_order: int


class AdminPlanOut(PlanOut):
    shops: int = 0


class PlanCreate(BaseModel):
    code: str = Field(pattern=r"^[a-z0-9-]{2,30}$")
    name: str = Field(min_length=2, max_length=60)
    description: str | None = Field(default=None, max_length=255)
    price_monthly_cents: int = Field(ge=0, le=10_000_000)
    max_branches: int | None = Field(default=None, ge=1)
    max_users: int | None = Field(default=None, ge=1)
    max_products: int | None = Field(default=None, ge=1)
    is_public: bool = True
    sort_order: int = 0


class PlanUpdate(BaseModel):
    """Only the fields sent are changed. Send null for a limit to make it unlimited."""

    name: str | None = Field(default=None, min_length=2, max_length=60)
    description: str | None = Field(default=None, max_length=255)
    price_monthly_cents: int | None = Field(default=None, ge=0, le=10_000_000)
    max_branches: int | None = Field(default=None, ge=1)
    max_users: int | None = Field(default=None, ge=1)
    max_products: int | None = Field(default=None, ge=1)
    is_public: bool | None = None
    is_active: bool | None = None
    sort_order: int | None = None


class SubscriptionBrief(BaseModel):
    status: StatusName
    plan_name: str | None
    trial_ends_at: datetime | None
    days_left: int | None
    blocked: bool


class Usage(BaseModel):
    branches: int
    users: int
    products: int


class SubscriptionOut(SubscriptionBrief):
    plan: PlanOut | None
    usage: Usage


class SubscriptionUpdate(BaseModel):
    """Admin change. Only the fields sent are changed."""

    plan_id: uuid.UUID | None = None
    status: StatusName | None = None
    trial_ends_at: datetime | None = None
