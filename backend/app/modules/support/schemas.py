import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal["question", "problem", "billing", "feature"]
Priority = Literal["low", "normal", "high", "urgent"]
StatusName = Literal["open", "waiting", "closed"]


class TicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=150)
    category: Category = "question"
    body: str = Field(min_length=3, max_length=5000)


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class AdminMessageCreate(MessageCreate):
    internal: bool = False


class TicketUpdate(BaseModel):
    """Admin change. Only the fields sent are changed; assigned_admin_id null = unassign."""

    status: StatusName | None = None
    priority: Priority | None = None
    assigned_admin_id: uuid.UUID | None = None


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    author_type: Literal["shop", "admin"]
    author_name: str
    body: str
    internal: bool
    created_at: datetime


class TicketRow(BaseModel):
    id: uuid.UUID
    number: int
    subject: str
    category: Category
    priority: Priority
    status: StatusName
    created_at: datetime
    last_message_at: datetime
    closed_at: datetime | None
    messages: int
    # Admin side only (None for shops).
    business_id: uuid.UUID | None = None
    business_name: str | None = None
    assigned_admin_id: uuid.UUID | None = None
    assigned_admin_name: str | None = None
    created_by_name: str | None = None
    # Admin side only: open tickets wait for the team. Target depends on priority (SLA_HOURS).
    waiting_since: datetime | None = None
    reply_due_at: datetime | None = None
    overdue: bool = False


class TicketDetail(TicketRow):
    thread: list[MessageOut]


class TicketPage(BaseModel):
    items: list[TicketRow]
    total: int
    page: int
    page_size: int
    counts: dict[str, int]


class Assignee(BaseModel):
    id: uuid.UUID
    name: str
    role: str


class CannedReplyIn(BaseModel):
    title: str = Field(min_length=2, max_length=80)
    body: str = Field(min_length=2, max_length=5000)


class CannedReplyOut(CannedReplyIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    updated_by: str | None
    updated_at: datetime
