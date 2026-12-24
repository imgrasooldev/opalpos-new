import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.phones import Phone
from app.modules.auth.models import Role
from app.modules.auth.schemas import USERNAME_PATTERN
from app.modules.business.schemas import BranchFields


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AdminLoginResponse(BaseModel):
    """Either a token, or mfa_required with a short ticket for the 2FA code step."""

    access_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None
    mfa_required: bool = False
    mfa_token: str | None = None


class AdminMfaRequest(BaseModel):
    mfa_token: str = Field(min_length=20, max_length=1024)
    code: str = Field(min_length=6, max_length=20, description="6-digit app code or a recovery code")


class AdminForgotRequest(BaseModel):
    email: EmailStr


class AdminResetRequest(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^[0-9]{6}$")
    password: str = Field(min_length=10, max_length=128)


AdminRoleName = Literal["super_admin", "support", "billing"]


class AdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    role: AdminRoleName
    totp_enabled: bool
    recovery_codes_left: int = 0


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class TotpSetupOut(BaseModel):
    secret: str
    otpauth_uri: str
    qr_svg: str


class CodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=20)


class TotpDisable(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=20)


class RecoveryCodesOut(BaseModel):
    codes: list[str]


class AdminMember(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    role: AdminRoleName
    is_active: bool
    totp_enabled: bool
    last_login_at: datetime | None
    created_at: datetime


class AdminCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    role: AdminRoleName
    password: str = Field(min_length=10, max_length=128)


class AdminMemberUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    role: AdminRoleName | None = None
    is_active: bool | None = None
    # A new password for another admin (your own is changed under My account).
    password: str | None = Field(default=None, min_length=10, max_length=128)


class DayCount(BaseModel):
    day: date
    count: int


class PlatformStats(BaseModel):
    businesses_total: int
    businesses_active: int
    businesses_suspended: int
    businesses_pending: int = 0
    users_total: int
    businesses_trialing: int = 0
    trials_ending_3d: int = 0
    businesses_expired: int = 0
    mrr_cents: int = 0
    new_businesses_7d: int
    new_businesses_30d: int
    signups_last_14_days: list[DayCount]
    # Shops per subscription status: trialing, active, past_due, expired, canceled.
    status_counts: dict[str, int] = {}


class BusinessRow(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    store_url: str | None = None
    email: str | None
    phone: str | None
    owner_name: str | None
    owner_username: str | None
    users_count: int
    branches_count: int
    is_active: bool
    # Empty: waiting for a super admin to approve it.
    approved_at: datetime | None = None
    created_at: datetime
    plan_id: uuid.UUID | None = None
    plan_name: str | None = None
    subscription_status: str = "active"
    trial_ends_at: datetime | None = None
    delete_after: datetime | None = None


class BusinessPage(BaseModel):
    items: list[BusinessRow]
    total: int
    page: int
    page_size: int


class StoreSetup(BranchFields):
    """One location of a shop we set up, and how many registers stand in it."""

    name: str = Field(min_length=2, max_length=150)
    registers: int = Field(default=1, ge=0, le=20)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Give the store a name.")
        return value


class BusinessCreate(BaseModel):
    """A shop added by a SaaS admin: starts on the free trial like a sign-up."""

    business_name: str = Field(min_length=2, max_length=150)
    owner_name: str = Field(min_length=2, max_length=150)
    username: str = Field(pattern=USERNAME_PATTERN)
    email: EmailStr | None = None
    phone: Phone = None
    password: str | None = Field(
        default=None,
        min_length=8,
        max_length=128,
        description="Owner's first password. Leave out to email the owner a set-your-password link.",
    )
    timezone: str = Field(default="America/New_York", min_length=3, max_length=64)
    slug: str | None = Field(
        default=None, max_length=40, description="Store web address; made from the name if empty"
    )
    plan_id: uuid.UUID | None = Field(
        default=None, description="Plan to try, hidden ones too; empty = the usual trial plan"
    )
    stores: list[StoreSetup] = Field(
        default_factory=list, max_length=20, description="Its locations; empty = one main branch"
    )

    @field_validator("username", mode="before")
    @classmethod
    def normalise_username(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class BusinessUpdate(BaseModel):
    """Only the fields sent are changed."""

    is_active: bool | None = None
    name: str | None = Field(default=None, min_length=2, max_length=150)
    slug: str | None = Field(default=None, max_length=40, description="Store web address")
    email: EmailStr | None = None
    phone: Phone = None
    timezone: str | None = Field(default=None, min_length=3, max_length=64)


class OwnerUpdate(BaseModel):
    """Only the fields sent are changed."""

    name: str | None = Field(default=None, min_length=2, max_length=150)
    username: str | None = Field(default=None, pattern=USERNAME_PATTERN)
    email: EmailStr | None = None
    phone: Phone = None

    @field_validator("username", mode="before")
    @classmethod
    def normalise_username(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class PasswordReset(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class BusinessUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    username: str
    email: str | None
    phone: str | None
    role: Role
    is_active: bool
    totp_enabled: bool = False  # two-step login on
    last_login_at: datetime | None


class BranchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    address: str | None
    is_active: bool


class BusinessDetail(BusinessRow):
    currency: str
    timezone: str
    owner: BusinessUser | None
    users: list[BusinessUser]
    branches: list[BranchOut]


class ActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    admin_name: str
    action: str
    detail: str | None
    created_at: datetime


class OwnerSession(BaseModel):
    """Short shop session for "Open as owner". No refresh token: it simply ends."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    temp_data_hours: int


class SignedOut(BaseModel):
    sessions: int


class TestData(BaseModel):
    """Rows admins added while open as the owner; each is deleted this many hours after it was made."""

    rows: int
    hours: int


class DeletionSchedule(BaseModel):
    days: int = Field(default=30, ge=1, le=90)
