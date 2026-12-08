"""Support tickets between a shop and the OpalPOS team."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin


class TicketStatus(enum.StrEnum):
    Open = "open"  # needs an answer from the OpalPOS team
    Waiting = "waiting"  # the team answered; waiting for the shop
    Closed = "closed"


class Ticket(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "tickets"

    number: Mapped[int] = mapped_column(unique=True)  # shown as #1042
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    subject: Mapped[str] = mapped_column(String(150))
    category: Mapped[str] = mapped_column(String(20))  # question | problem | billing | feature
    priority: Mapped[str] = mapped_column(String(10), default="normal")  # low | normal | high | urgent
    status: Mapped[str] = mapped_column(String(10), default=TicketStatus.Open, index=True)
    assigned_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("platform_admins.id", ondelete="SET NULL"), index=True
    )
    last_message_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TicketMessage(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "ticket_messages"

    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    author_type: Mapped[str] = mapped_column(String(10))  # shop | admin
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("platform_admins.id", ondelete="SET NULL"))
    author_name: Mapped[str] = mapped_column(String(150))
    body: Mapped[str] = mapped_column(Text)
    internal: Mapped[bool] = mapped_column(default=False)  # admin-only note, never shown to the shop


class CannedReply(IdMixin, TimestampMixin, Base):
    """A ready answer the team picks when replying. {name}, {shop} and {me} are filled in."""

    __tablename__ = "canned_replies"

    title: Mapped[str] = mapped_column(String(80))
    body: Mapped[str] = mapped_column(Text)
    updated_by: Mapped[str | None] = mapped_column(String(150))
