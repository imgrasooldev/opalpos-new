import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.phones import Phone
from app.modules.auth.models import Role
from app.modules.billing.schemas import SubscriptionBrief

USERNAME_PATTERN = r"^[a-z0-9._]{3,30}$"


class RegisterRequest(BaseModel):
    business_name: str = Field(min_length=2, max_length=150)
    owner_name: str = Field(min_length=2, max_length=150)
    username: str = Field(
        pattern=USERNAME_PATTERN,
        description="3 to 30 characters: small letters, numbers, dot or underscore",
    )
    email: EmailStr | None = None
    phone: Phone = None
    password: str = Field(min_length=8, max_length=128)
    device_name: str | None = Field(default=None, max_length=100)
    slug: str | None = Field(
        default=None,
        max_length=40,
        description="Store web address (puff.<domain>); made from the name if empty",
    )
    referral_code: str | None = Field(default=None, max_length=12, description="From a ?ref= link")
    plan_id: uuid.UUID | None = Field(
        default=None, description="Plan to try (GET /platform/plans); empty = the usual trial plan"
    )

    @field_validator("username", mode="before")
    @classmethod
    def normalise_username(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @model_validator(mode="after")
    def email_or_phone(self) -> RegisterRequest:
        if not self.email and not self.phone:
            raise ValueError("Give an email or a phone number.")
        return self


class LoginRequest(BaseModel):
    login: str = Field(min_length=3, max_length=255, description="Username, email or phone number")
    password: str = Field(min_length=1, max_length=128)
    device_name: str | None = Field(default=None, max_length=100)
    # Set when logging in on a store's own address: the account must belong to that store.
    store: str | None = Field(default=None, max_length=40)


class ForgotPasswordRequest(BaseModel):
    login: str = Field(min_length=3, max_length=255, description="Username, email or phone number")


class ResetPasswordRequest(BaseModel):
    login: str = Field(min_length=3, max_length=255)
    code: str = Field(pattern=r"^[0-9]{6}$")
    password: str = Field(min_length=8, max_length=128)


class SetPasswordRequest(BaseModel):
    token: str = Field(min_length=20, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class MessageOut(BaseModel):
    message: str


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class TwoStepNeeded(BaseModel):
    """The password was right; now a code from their authenticator app (POST /auth/login/code)."""

    two_step_required: bool = True
    two_step_token: str


class TwoStepLogin(BaseModel):
    two_step_token: str = Field(max_length=2000)
    code: str = Field(min_length=6, max_length=20, description="6-digit app code or a recovery code")
    device_name: str | None = Field(default=None, max_length=100)


class TwoStepSetup(BaseModel):
    secret: str
    otpauth_uri: str
    qr_svg: str


class TwoStepCode(BaseModel):
    code: str = Field(min_length=6, max_length=20)


class TwoStepOff(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=20)


class RecoveryCodes(BaseModel):
    codes: list[str]


class AdminView(BaseModel):
    """Set when a SaaS admin opened the shop as this user ("Open as owner")."""

    admin_name: str
    ends_at: datetime
    temp_data_hours: int
    # Filling the shop for its owner: rows added stay.
    setup: bool = False


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    username: str
    name: str
    email: str | None
    phone: str | None
    role: Role
    role_name: str = ""
    permissions: list[str] = []
    has_pin: bool = False
    two_step: bool = False
    recovery_codes_left: int = 0
    # Logs in with a password (not PIN only), so two-step login applies.
    password_login: bool = True
    # Set after a PIN switch: who opened this device with a password.
    device_admin: str | None = None
    # Set after a PIN log-in on a register nobody opened with a password: the register's name.
    device_register: str | None = None
    admin_view: AdminView | None = None
    subscription: SubscriptionBrief | None = None
