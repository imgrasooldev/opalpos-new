"""Roles a shop makes for its own staff, and which admins a staff member can switch in under."""

import uuid

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, IdMixin, TimestampMixin


class BusinessRole(IdMixin, TimestampMixin, Base):
    """A shop's own role: a name and a list of permission keys (see app.modules.team.permissions)."""

    __tablename__ = "business_roles"
    __table_args__ = (UniqueConstraint("business_id", "name"),)

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list)
    # People in this role have no password: they come in on a shop device with their 4-digit PIN.
    pin_login: Mapped[bool] = mapped_column(default=False)


class UserAdmin(Base):
    """user_id may switch in with their PIN on a device where admin_id logged in with a password."""

    __tablename__ = "user_admins"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    admin_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
