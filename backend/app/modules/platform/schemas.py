import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.billing.schemas import PlanOut

BannerLevel = Literal["info", "warning", "critical"]
Rollout = Literal["everyone", "nobody", "selected"]


class PlatformSettingsOut(BaseModel):
    signups_open: bool
    trial_days: int
    trial_plan_code: str
    banner_enabled: bool
    banner_message: str
    banner_level: BannerLevel
    banner_link: str | None
    past_due_after_days: int
    block_after_days: int
    updated_at: datetime | None = None
    updated_by: str | None = None


class PlatformSettingsUpdate(BaseModel):
    signups_open: bool | None = None
    trial_days: int | None = Field(default=None, ge=0, le=365)
    trial_plan_code: str | None = Field(default=None, pattern=r"^[a-z0-9-]{2,30}$")
    banner_enabled: bool | None = None
    banner_message: str | None = Field(default=None, max_length=300)
    banner_level: BannerLevel | None = None
    # Only a full https:// address or a page of the app ("/..."): never javascript:, data: or "//other.site".
    banner_link: str | None = Field(default=None, max_length=255, pattern=r"^(https://\S+|/([^/\\\s]\S*)?)$")
    past_due_after_days: int | None = Field(default=None, ge=0, le=60)
    block_after_days: int | None = Field(default=None, ge=1, le=180)


class Banner(BaseModel):
    message: str
    level: BannerLevel
    link: str | None


class PlatformStatus(BaseModel):
    """Public: what the login, sign-up and shop pages need before anyone signs in."""

    signups_open: bool
    banner: Banner | None


class SignupPlans(BaseModel):
    """Public: plans to choose from on the sign-up page, and the trial they start with."""

    trial_days: int
    # Picked when the visitor doesn't choose; None when that plan is hidden.
    trial_plan_id: uuid.UUID | None
    plans: list[PlanOut]


class ShopRef(BaseModel):
    id: uuid.UUID
    name: str


class FeatureFlagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    name: str
    description: str | None
    rollout: Rollout
    shops: list[ShopRef] = []
    created_at: datetime


class FeatureFlagCreate(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9_]{2,40}$")
    name: str = Field(min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=255)
    rollout: Rollout = "nobody"
    shop_ids: list[uuid.UUID] = Field(default_factory=list, max_length=1000)


class FeatureFlagUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=255)
    rollout: Rollout | None = None
    shop_ids: list[uuid.UUID] | None = Field(default=None, max_length=1000)


class ShopFeatures(BaseModel):
    """Keys of the feature flags that are on for this shop."""

    features: list[str]


class AuditEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    admin_id: uuid.UUID | None
    admin_name: str
    business_id: uuid.UUID | None
    business_name: str | None
    action: str
    detail: str | None
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditEntry]
    total: int
    page: int
    pages: int
    actions: list[str]
    admins: list[ShopRef]
