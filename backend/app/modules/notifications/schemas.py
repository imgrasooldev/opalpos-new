import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    level: Literal["info", "warning"]
    title: str
    body: str | None
    link: str | None
    read_at: datetime | None
    created_at: datetime


class Inbox(BaseModel):
    items: list[NotificationOut]
    unread: int


class AnnouncementCreate(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    body: str = Field(min_length=3, max_length=1000)
    level: Literal["info", "warning"] = "info"
    audience: Literal["owners", "everyone"] = "owners"
    link: str | None = Field(
        default=None, pattern=r"^/([A-Za-z0-9_\-?=&.][A-Za-z0-9/_\-?=&.]*)?$", max_length=255
    )
    email: bool = False


class AnnouncementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    body: str
    level: str
    audience: str
    link: str | None
    emailed: bool
    recipients: int
    admin_name: str
    created_at: datetime
