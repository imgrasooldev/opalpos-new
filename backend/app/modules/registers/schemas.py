import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

Cash = Annotated[Decimal, Field(ge=0, le=1_000_000, decimal_places=2)]
CashMoved = Annotated[Decimal, Field(gt=0, le=1_000_000, decimal_places=2)]


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    branch_id: uuid.UUID
    department_id: uuid.UUID | None = None


class RegisterUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    branch_id: uuid.UUID | None = None
    # A department of the register's location, or null for none.
    department_id: uuid.UUID | None = None
    is_active: bool | None = None


class OpenDrawer(BaseModel):
    id: uuid.UUID
    opened_at: datetime
    opened_by: str | None
    opening_cash: Decimal
    # Cash moved to the safe so far.
    drops: Decimal = Decimal(0)
    # None with a blind count, for people who can't see it.
    expected_cash: Decimal | None
    blind: bool = False
    # The drawer holds more than the shop's safe drop amount: move some to the safe.
    drop_due: bool = False


class RegisterOut(BaseModel):
    id: uuid.UUID
    name: str
    branch_id: uuid.UUID
    branch_name: str
    department_id: uuid.UUID | None = None
    department_name: str | None = None
    is_active: bool
    paired: bool
    device_name: str | None
    paired_at: datetime | None
    last_seen_at: datetime | None
    # Shown once, right after it is made.
    pair_code: str | None = None
    pair_code_expires_at: datetime | None = None
    drawer: OpenDrawer | None


class PairIn(BaseModel):
    code: str = Field(min_length=6, max_length=12)
    device_name: str | None = Field(default=None, max_length=100)


class Paired(BaseModel):
    device_token: str
    device: RegisterOut


class ClockState(BaseModel):
    clocked_in: bool
    since: datetime | None
    branch_name: str | None
    job_name: str | None = None


class JobPick(BaseModel):
    id: uuid.UUID
    name: str


class Uncounted(BaseModel):
    """The register's last drawer, ended by the nightly job and not counted yet."""

    id: uuid.UUID
    opened_at: datetime
    # None with a blind count, for people who can't see it.
    expected_cash: Decimal | None


class Here(BaseModel):
    """What a paired device shows: its register, the drawer, and the person using it."""

    uncounted: Uncounted | None = None
    # The shop's usual starting cash: the first PIN of the day starts the drawer with it.
    starting_cash: Decimal | None = None

    device: RegisterOut
    allowed_here: bool
    can_use_drawer: bool
    clock: ClockState
    # The jobs they can clock in as; with more than one they pick.
    jobs: list[JobPick] = []


class DrawerStart(BaseModel):
    opening_cash: Cash
    # The count of the last drawer, when the nightly job ended it (Here.uncounted).
    last_counted: Cash | None = None
    approver_pin: str | None = Field(default=None, pattern=r"^\d{4}$")


class DrawerMove(BaseModel):
    # drop = a safe drop: cash moved from the drawer to the safe (no reason needed).
    kind: Literal["pay_in", "pay_out", "drop"]
    amount: CashMoved
    note: str | None = Field(default=None, max_length=200)
    # A manager's PIN, when the shop asks for approval (403 approval_needed without it).
    approver_pin: str | None = Field(default=None, pattern=r"^\d{4}$")


class DrawerCount(BaseModel):
    counted_cash: Cash
    note: str | None = Field(default=None, max_length=200)


class CountResult(BaseModel):
    counted_cash: Decimal
    # None with a blind count.
    expected_cash: Decimal | None = None
    difference: Decimal | None = None


class DrawerEnd(BaseModel):
    counted_cash: Cash
    note: str | None = Field(default=None, max_length=500)
    approver_pin: str | None = Field(default=None, pattern=r"^\d{4}$")


class DrawerEventOut(BaseModel):
    id: uuid.UUID
    kind: str
    amount: Decimal
    # For a count: what the drawer should have held then.
    expected: Decimal | None = None
    note: str | None
    user_name: str | None
    approved_by: str | None = None
    created_at: datetime


class DrawerOut(BaseModel):
    id: uuid.UUID
    register_id: uuid.UUID
    register_name: str
    branch_id: uuid.UUID
    branch_name: str
    opened_at: datetime
    opened_by: str | None
    opening_cash: Decimal
    pay_in: Decimal
    pay_out: Decimal
    drops: Decimal = Decimal(0)
    # Cash taken on sales less cash given back on returns.
    cash_sales: Decimal = Decimal(0)
    # None in a blind count's answer to the cashier.
    expected_cash: Decimal | None
    closed_at: datetime | None
    closed_by: str | None
    counted_cash: Decimal | None
    difference: Decimal | None
    note: str | None
    close_approved_by: str | None = None
    auto_closed: bool = False
    events: list[DrawerEventOut] = []


class DrawerPage(BaseModel):
    items: list[DrawerOut]
    total: int


class ClockIn(BaseModel):
    action: Literal["in", "out"]
    # Which of their jobs; needed when they have more than one (409 pick_job).
    job_id: uuid.UUID | None = None


class ClockResult(BaseModel):
    clock: ClockState
    # Set when clocking in here ended a shift still open at another location.
    ended_elsewhere: str | None = None


class TimeEntryOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    user_name: str
    branch_id: uuid.UUID
    branch_name: str
    clock_in: datetime
    clock_out: datetime | None
    hours: Decimal | None
    note: str | None
    edited: bool
    job_name: str | None = None
    # Rate and pay only for people with pay.view.
    hourly_rate: Decimal | None = None
    pay: Decimal | None = None


class TimeEntryPage(BaseModel):
    items: list[TimeEntryOut]
    total_hours: Decimal
    total_pay: Decimal | None = None


class TimeEntryUpdate(BaseModel):
    clock_in: datetime
    clock_out: datetime | None
    note: str | None = Field(default=None, max_length=200)
