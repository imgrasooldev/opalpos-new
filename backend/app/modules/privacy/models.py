"""Privacy requests (CCPA): a person asking to see, delete or correct their data."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, IdMixin, utcnow


class DataRequest(IdMixin, Base):
    """One request and how it was handled. Kept 24 months, as the CCPA rules ask.

    kind: access | delete | correct | opt_out. source: shop (done in the app) | admin (logged by us).
    status: open | done | denied. The subject is stored masked ("M. L., m***@gmail.com").
    """

    __tablename__ = "data_requests"

    business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("businesses.id", ondelete="SET NULL"), index=True
    )
    shop_name: Mapped[str | None] = mapped_column(String(150))
    kind: Mapped[str] = mapped_column(String(10))
    subject: Mapped[str] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    handled_by: Mapped[str | None] = mapped_column(String(150))
    note: Mapped[str | None] = mapped_column(String(500))
