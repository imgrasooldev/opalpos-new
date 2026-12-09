import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator

from app.modules.business import stores

# US states, DC and territories (USPS codes).
US_STATES = set(
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND "
    "OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY AS GU MP PR VI".split()
)
LOGO_PATTERN = re.compile(r"^data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$")
MAX_LOGO_CHARS = 400_000  # about 300 KB of image


def _state(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    value = value.strip().upper()
    if value not in US_STATES:
        raise ValueError("Use the 2-letter state code, e.g. TX.")
    return value


def _zip(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    value = value.strip()
    if not re.fullmatch(r"\d{5}(-\d{4})?", value):
        raise ValueError("ZIP code is 5 digits (or ZIP+4).")
    return value


class BusinessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    email: str | None
    phone: str | None
    currency: str
    timezone: str
    legal_name: str | None
    website: str | None
    tax_id: str | None
    address_line1: str | None
    address_line2: str | None
    city: str | None
    state: str | None
    postal_code: str | None
    country: str
    logo: str | None
    date_format: str
    time_format: str
    fiscal_year_start: int
    week_start: str
    created_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def store_url(self) -> str | None:
        return stores.store_url(self.slug)


class StoreOut(BaseModel):
    slug: str
    name: str


class BusinessUpdate(BaseModel):
    """Only the fields sent are changed. Send null (or "") to clear an optional field."""

    name: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, min_length=7, max_length=30)
    timezone: str | None = Field(default=None, min_length=3, max_length=64)
    legal_name: str | None = Field(default=None, max_length=150)
    website: str | None = Field(default=None, max_length=255)
    tax_id: str | None = Field(default=None, max_length=20)
    address_line1: str | None = Field(default=None, max_length=200)
    address_line2: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = None
    postal_code: str | None = None
    logo: str | None = None
    date_format: Literal["MM/DD/YYYY", "DD/MM/YYYY", "YYYY-MM-DD"] | None = None
    time_format: Literal["12h", "24h"] | None = None
    fiscal_year_start: int | None = Field(default=None, ge=1, le=12)
    week_start: Literal["sunday", "monday"] | None = None

    @field_validator("state")
    @classmethod
    def _check_state(cls, value: str | None) -> str | None:
        return _state(value)

    @field_validator("postal_code")
    @classmethod
    def _check_zip(cls, value: str | None) -> str | None:
        return _zip(value)

    @field_validator("tax_id")
    @classmethod
    def _ein(cls, value: str | None) -> str | None:
        if not value:
            return None
        digits = re.sub(r"\D", "", value)
        if len(digits) != 9:
            raise ValueError("EIN is 9 digits, e.g. 12-3456789.")
        return f"{digits[:2]}-{digits[2:]}"

    @field_validator("website")
    @classmethod
    def _website(cls, value: str | None) -> str | None:
        if not value:
            return None
        value = value.strip()
        if not re.match(r"^https?://", value):
            value = f"https://{value}"
        if not re.fullmatch(r"https?://[^\s/$.?#].[^\s]*", value):
            raise ValueError("Enter a web address, e.g. www.yourshop.com.")
        return value

    @field_validator("logo")
    @classmethod
    def _logo(cls, value: str | None) -> str | None:
        if not value:
            return None
        if len(value) > MAX_LOGO_CHARS:
            raise ValueError("The logo is too big. Use a PNG, JPG or WebP under 300 KB.")
        if not LOGO_PATTERN.match(value):
            raise ValueError("The logo must be a PNG, JPG or WebP image.")
        return value


class OpeningHours(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: int = Field(ge=0, le=6)  # 0 = Sunday
    open: str = Field(default="09:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    close: str = Field(default="21:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$|^24:00$")
    closed: bool = False


class BranchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    address: str | None
    address_line2: str | None
    city: str | None
    state: str | None
    postal_code: str | None
    phone: str | None
    hours: list[OpeningHours] | None
    price_list_id: uuid.UUID | None
    is_active: bool
    created_at: datetime


class BranchFields(BaseModel):
    address: str | None = Field(default=None, max_length=500)
    address_line2: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = None
    postal_code: str | None = None
    phone: str | None = Field(default=None, max_length=30)
    hours: list[OpeningHours] | None = None
    # Price list used at this location; null = the items' own prices.
    price_list_id: uuid.UUID | None = None

    @field_validator("state")
    @classmethod
    def _check_state(cls, value: str | None) -> str | None:
        return _state(value)

    @field_validator("postal_code")
    @classmethod
    def _check_zip(cls, value: str | None) -> str | None:
        return _zip(value)

    @field_validator("hours")
    @classmethod
    def _hours(cls, value: list[OpeningHours] | None) -> list[OpeningHours] | None:
        if value is None:
            return None
        if sorted(h.day for h in value) != list(range(7)):
            raise ValueError("Give opening hours for each day of the week once.")
        for h in value:
            if not h.closed and h.close <= h.open:
                raise ValueError("Closing time must be after opening time.")
        return sorted(value, key=lambda h: h.day)


class BranchCreate(BranchFields):
    name: str = Field(min_length=2, max_length=150)


class BranchUpdate(BranchFields):
    """Only the fields sent are changed."""

    name: str | None = Field(default=None, min_length=2, max_length=150)
    is_active: bool | None = None
