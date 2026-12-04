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


class ReportMonth(BaseModel):
    """One calendar month (UTC). Money in cents; rates are 0..1, None when there is nothing to divide by."""

    month: str  # "2026-12"
    mrr_start_cents: int
    mrr_end_cents: int
    new_cents: int  # new paying shops and trials that started paying
    expansion_cents: int  # upgrades
    contraction_cents: int  # downgrades
    churned_cents: int  # paying shops that stopped (canceled, suspended, deleted)
    reactivation_cents: int  # stopped shops that pay again
    signups: int
    conversions: int
    trials_ended: int  # trials that ended without paying
    churned_shops: int
    paying_start: int
    paying_end: int
    churn_rate: float | None
    conversion_rate: float | None


class ReportSummary(BaseModel):
    mrr_cents: int
    arr_cents: int
    paying_shops: int
    trialing_shops: int
    arpa_cents: int  # average revenue per paying shop
    last_month: str | None
    churn_rate_last_month: float | None
    conversion_rate_last_month: float | None


class PlanShare(BaseModel):
    plan_id: uuid.UUID
    name: str
    price_monthly_cents: int
    paying_shops: int
    mrr_cents: int


class ReportOut(BaseModel):
    generated_at: datetime
    summary: ReportSummary
    months: list[ReportMonth]
    plans: list[PlanShare]
