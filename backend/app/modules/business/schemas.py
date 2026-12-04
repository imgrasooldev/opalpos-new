import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field

from app.modules.business import stores


class BusinessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    email: str | None
    phone: str | None
    currency: str
    timezone: str
    created_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def store_url(self) -> str | None:
        return stores.store_url(self.slug)


class StoreOut(BaseModel):
    slug: str
    name: str


class BusinessUpdate(BaseModel):
    """Only the fields sent are changed."""

    name: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, min_length=7, max_length=30)
    timezone: str | None = Field(default=None, min_length=3, max_length=64)


class BranchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    address: str | None
    is_active: bool
    created_at: datetime


class BranchCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    address: str | None = Field(default=None, max_length=500)


class BranchUpdate(BaseModel):
    """Only the fields sent are changed."""

    name: str | None = Field(default=None, min_length=2, max_length=150)
    address: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
