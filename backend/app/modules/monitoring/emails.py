"""SaaS admin > Emails: what the app sent, to whom, and whether the mail server took it."""

import math
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, EmailStr
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import mailer
from app.core.config import get_settings
from app.core.sorting import SortParam, apply_sort
from app.modules.admin.audit import audit
from app.modules.admin.deps import SuperAdmin, SupportAdmin
from app.modules.auth.deps import SessionDep
from app.modules.monitoring.models import EmailLog

router = APIRouter(prefix="/admin/emails", tags=["saas admin"])

PAGE_SIZE = 50
KEEP_DAYS = 90


class EmailRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    to: str
    subject: str
    status: str
    error: str | None


class EmailSetup(BaseModel):
    """Shown on the page so the admin knows why nothing goes out. Never the password."""

    configured: bool
    host: str | None
    port: int
    sender: str
    user_set: bool


class EmailPage(BaseModel):
    items: list[EmailRow]
    total: int
    page: int
    pages: int
    setup: EmailSetup
    counts_7d: dict[str, int]


class TestEmail(BaseModel):
    to: EmailStr


def setup() -> EmailSetup:
    settings = get_settings()
    return EmailSetup(
        configured=mailer.is_configured(),
        host=settings.smtp_host or None,
        port=settings.smtp_port,
        sender=settings.smtp_from,
        user_set=bool(settings.smtp_user),
    )


@router.get("", response_model=EmailPage)
async def email_log(
    _: SupportAdmin,
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    status: Literal["sent", "failed", "not_sent"] | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort: SortParam = None,
) -> EmailPage:
    """Newest first. Kept for 90 days."""
    query = select(EmailLog)
    if status:
        query = query.where(EmailLog.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.where(EmailLog.to.ilike(like) | EmailLog.subject.ilike(like))
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        apply_sort(
            query,
            sort,
            {
                "when": EmailLog.created_at,
                "to": func.lower(EmailLog.to),
                "subject": func.lower(EmailLog.subject),
                "status": EmailLog.status,
            },
            "-when",
            EmailLog.id,
        )
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
    )
    since = datetime.now(UTC) - timedelta(days=7)
    counts = await session.execute(
        select(EmailLog.status, func.count()).where(EmailLog.created_at >= since).group_by(EmailLog.status)
    )
    return EmailPage(
        items=[EmailRow.model_validate(row) for row in rows],
        total=total,
        page=page,
        pages=max(1, math.ceil(total / PAGE_SIZE)),
        setup=setup(),
        counts_7d={name: count for name, count in counts.all()},
    )


@router.post("/test", response_model=EmailRow)
async def send_test(data: TestEmail, admin: SuperAdmin, session: SessionDep) -> EmailRow:
    """Send one email now and return how it went (to check the SMTP settings)."""
    await mailer.send_email(
        str(data.to),
        "OpalPOS test email",
        f"Hello,\n\nThis is a test email from OpalPOS, sent by {admin.name} from the admin panel.\n\n"
        "If you can read this, email sending works.\n\nThanks,\nThe OpalPOS team",
    )
    audit(session, admin, "sent_test_email", str(data.to))
    await session.commit()
    row = await session.scalar(
        select(EmailLog).where(EmailLog.to == str(data.to)).order_by(EmailLog.created_at.desc()).limit(1)
    )
    assert row is not None
    return EmailRow.model_validate(row)


async def delete_old(session: AsyncSession) -> int:
    cutoff = datetime.now(UTC) - timedelta(days=KEEP_DAYS)
    result = await session.execute(delete(EmailLog).where(EmailLog.created_at < cutoff))
    return int(result.rowcount or 0)  # type: ignore[attr-defined]
