import re
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.modules.business.schemas import _state, _zip


def clean_phone(value: str | None) -> str | None:
    """US numbers become 10 digits ("2125550123"); other countries keep a "+" and their code."""
    if value is None or not value.strip():
        return None
    text = value.strip()
    digits = re.sub(r"\D", "", text)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    elif text.startswith("+") and not (len(digits) == 10 and text.startswith("+1")):
        if not 8 <= len(digits) <= 15:
            raise ValueError("Enter a valid phone number.")
        return "+" + digits
    if len(digits) != 10 or digits[0] in "01" or digits[3] in "01":
        raise ValueError("Enter a 10-digit US phone number, e.g. (212) 555-0123.")
    return digits


def age_on(birthday: date, day: date) -> int:
    return day.year - birthday.year - ((day.month, day.day) < (birthday.month, birthday.day))


def _birthday(value: date | None) -> date | None:
    if value is not None and not date(1900, 1, 1) <= value <= date.today():
        raise ValueError("Enter a real birthday.")
    return value


class _Person(BaseModel):
    first_name: str | None = Field(default=None, max_length=80)
    last_name: str | None = Field(default=None, max_length=80)
    phone: str | None = Field(default=None, max_length=30)
    email: EmailStr | None = None
    birthday: date | None = None
    email_marketing: bool = False
    sms_marketing: bool = False

    @field_validator("first_name", "last_name", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return (value.strip() or None) if isinstance(value, str) else value

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, value: object) -> object:
        return (value.strip().lower() or None) if isinstance(value, str) else value

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str | None) -> str | None:
        return clean_phone(value)

    @field_validator("birthday")
    @classmethod
    def _check_birthday(cls, value: date | None) -> date | None:
        return _birthday(value)

    @model_validator(mode="after")
    def _consent(self) -> _Person:
        if self.sms_marketing and not self.phone:
            raise ValueError("Text messages need a phone number.")
        if self.email_marketing and not self.email:
            raise ValueError("Email marketing needs an email address.")
        return self


class CustomerIn(_Person):
    company: str | None = Field(default=None, max_length=150)
    address: str | None = Field(default=None, max_length=200)
    address_line2: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = None
    postal_code: str | None = None
    note: str | None = Field(default=None, max_length=2000)
    price_list_id: uuid.UUID | None = None
    tax_exempt: bool = False
    tax_exempt_id: str | None = Field(default=None, max_length=50)
    group_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    # Staff checked a photo ID just now (21+). The ID number is never sent or kept.
    id_checked: bool = False
    # Only used when adding: where this customer came from.
    source: Literal["manual", "checkout", "id_scan"] = "manual"

    @field_validator("state")
    @classmethod
    def _check_state(cls, value: str | None) -> str | None:
        return _state(value)

    @field_validator("postal_code")
    @classmethod
    def _check_zip(cls, value: str | None) -> str | None:
        return _zip(value)

    @model_validator(mode="after")
    def _someone(self) -> CustomerIn:
        if not (self.first_name or self.last_name or self.phone or self.email or self.company):
            raise ValueError("Give a name, phone number, email or company.")
        return self


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    first_name: str | None
    last_name: str | None
    phone: str | None
    email: str | None
    birthday: date | None
    age: int | None
    company: str | None
    address: str | None
    address_line2: str | None
    city: str | None
    state: str | None
    postal_code: str | None
    note: str | None
    price_list_id: uuid.UUID | None
    tax_exempt: bool
    tax_exempt_id: str | None
    email_marketing: bool
    sms_marketing: bool
    marketing_updated_at: datetime | None
    source: str
    id_checked_at: datetime | None
    points: int = 0
    group_ids: list[uuid.UUID]
    created_at: datetime
    updated_at: datetime


class CustomerRow(BaseModel):
    id: uuid.UUID
    name: str
    phone: str | None
    email: str | None
    company: str | None
    birthday: date | None
    groups: list[str]
    email_marketing: bool
    sms_marketing: bool
    source: str
    created_at: datetime


class CustomerPage(BaseModel):
    items: list[CustomerRow]
    total: int
    page: int
    page_size: int


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    # Prices for everyone in the group at checkout; null = none. Left out in a change: stays as it is.
    price_list_id: uuid.UUID | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class GroupOut(BaseModel):
    id: uuid.UUID
    name: str
    members: int
    price_list_id: uuid.UUID | None
    price_list: str | None


class CustomerBulk(BaseModel):
    action: Literal["delete", "add_group", "remove_group"]
    ids: list[uuid.UUID] = Field(min_length=1, max_length=1000)
    group_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _group(self) -> CustomerBulk:
        if self.action != "delete" and self.group_id is None:
            raise ValueError("Choose a group.")
        return self


class BulkResult(BaseModel):
    changed: int


class ImportIn(BaseModel):
    csv: str = Field(min_length=1, max_length=5_000_000)


class ImportResult(BaseModel):
    created: int
    updated: int
    skipped: int
    errors: list[str]


# ---------- Sign-up form (QR code at the counter) ----------


class SignupSettings(BaseModel):
    enabled: bool


class SignupInfo(BaseModel):
    """What the public sign-up page needs to know."""

    name: str
    enabled: bool


class SignupIn(_Person):
    first_name: str = Field(min_length=1, max_length=80)
    birthday: date
    # Internal: left empty by people; bots fill it in.
    website: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _contact(self) -> SignupIn:
        if not (self.phone or self.email):
            raise ValueError("Give a phone number or an email.")
        return self
