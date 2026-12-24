import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

StatusName = Literal["trialing", "active", "past_due", "expired", "canceled", "unpaid"]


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
    max_branches: int | None = Field(default=None, ge=1, le=1_000_000)
    max_users: int | None = Field(default=None, ge=1, le=1_000_000)
    max_products: int | None = Field(default=None, ge=1, le=1_000_000)
    is_public: bool = True
    sort_order: int = Field(default=0, ge=0, le=10_000)


class PlanUpdate(BaseModel):
    """Only the fields sent are changed. Send null for a limit to make it unlimited."""

    name: str | None = Field(default=None, min_length=2, max_length=60)
    description: str | None = Field(default=None, max_length=255)
    price_monthly_cents: int | None = Field(default=None, ge=0, le=10_000_000)
    max_branches: int | None = Field(default=None, ge=1, le=1_000_000)
    max_users: int | None = Field(default=None, ge=1, le=1_000_000)
    max_products: int | None = Field(default=None, ge=1, le=1_000_000)
    is_public: bool | None = None
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10_000)


class SubscriptionBrief(BaseModel):
    status: StatusName
    plan_name: str | None
    trial_ends_at: datetime | None
    days_left: int | None
    blocked: bool
    # Waiting for a super admin to approve the shop.
    pending: bool = False
    # The plan costs nothing: the shop stays open when the trial ends.
    free_plan: bool = False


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


InvoiceStatusName = Literal["open", "paid", "void"]
MethodName = Literal["card", "ach", "check", "cash", "credit", "other"]


class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    number: str
    business_id: uuid.UUID | None
    business_name: str
    plan_name: str | None
    description: str
    period_start: date | None
    period_end: date | None
    amount_cents: int
    discount_cents: int = 0
    discount_code: str | None = None
    paid_cents: int
    status: InvoiceStatusName
    due_on: date
    paid_at: datetime | None
    notes: str | None
    created_by: str
    created_at: datetime
    overdue: bool = False


class InvoiceCreate(BaseModel):
    business_id: uuid.UUID
    # Empty: the shop's plan price for the month of period_start (this month if that is empty too).
    amount_cents: int | None = Field(default=None, ge=1, le=10_000_000)
    description: str | None = Field(default=None, max_length=255)
    period_start: date | None = None
    period_end: date | None = None
    due_on: date | None = None
    notes: str | None = Field(default=None, max_length=500)


class InvoiceRun(BaseModel):
    """Bill every paying shop (active or payment due, on a paid plan) for one month."""

    month: str | None = Field(default=None, pattern=r"^20[0-9]{2}-(0[1-9]|1[0-2])$")
    due_in_days: int = Field(default=7, ge=0, le=90)


class InvoiceRunOut(BaseModel):
    created: int
    skipped: int


class InvoicePage(BaseModel):
    items: list[InvoiceOut]
    total: int
    page: int
    pages: int


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID | None
    business_name: str
    invoice_id: uuid.UUID | None
    invoice_number: str | None = None
    amount_cents: int
    method: MethodName
    reference: str | None
    received_on: date
    notes: str | None
    recorded_by: str
    created_at: datetime
    refunded_cents: int = 0


class PaymentCreate(BaseModel):
    business_id: uuid.UUID
    invoice_id: uuid.UUID | None = None
    amount_cents: int = Field(ge=1, le=10_000_000)
    method: MethodName
    reference: str | None = Field(default=None, max_length=100)
    received_on: date | None = None
    notes: str | None = Field(default=None, max_length=500)


class PaymentPage(BaseModel):
    items: list[PaymentOut]
    total: int
    page: int
    pages: int


class MonthCents(BaseModel):
    month: str  # "2026-12"
    cents: int


class AgingBucket(BaseModel):
    """Overdue money by how late it is."""

    label: str  # "1-30 days", "31-60 days", "61-90 days", "90+ days"
    cents: int
    count: int


class BillingOverview(BaseModel):
    open_cents: int
    open_count: int
    overdue_cents: int
    overdue_count: int
    collected_this_month_cents: int
    payments_this_month: int
    collected_by_month: list[MonthCents] = []  # last 6 months, oldest first
    billed_by_month: list[MonthCents] = []  # invoices made (not void), same months
    aging: list[AgingBucket] = []


class ShopInvoice(BaseModel):
    """What a shop sees of its own bills."""

    model_config = ConfigDict(from_attributes=True)

    number: str
    description: str
    period_start: date | None
    period_end: date | None
    amount_cents: int
    discount_cents: int = 0
    discount_code: str | None = None
    paid_cents: int
    status: InvoiceStatusName
    due_on: date
    paid_at: datetime | None
    overdue: bool = False
