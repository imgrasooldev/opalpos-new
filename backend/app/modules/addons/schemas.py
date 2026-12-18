from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ShopAddonOut(BaseModel):
    code: str
    name: str
    description: str | None
    price_monthly_cents: int
    is_on: bool
    free: bool
    # During the free trial every add-on works without being turned on.
    in_trial: bool
    # It works right now (on, or in the trial).
    usable: bool
    # Can be turned on (OpalPOS still offers it).
    available: bool
    started_at: datetime | None


class AddonSwitch(BaseModel):
    on: bool


class AdminAddonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    description: str | None
    price_monthly_cents: int
    is_active: bool
    sort_order: int
    shops: int = 0
    paying: int = 0


class AddonUpdate(BaseModel):
    """Only the fields sent are changed."""

    name: str | None = Field(default=None, min_length=2, max_length=60)
    description: str | None = Field(default=None, max_length=255)
    price_monthly_cents: int | None = Field(default=None, ge=0, le=1_000_000)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10_000)


class AdminShopAddon(BaseModel):
    on: bool
    free: bool = False
