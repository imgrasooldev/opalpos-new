"""SaaS admin > Emails: what the app sent, to whom, and whether the mail server took it."""

import math
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import mailer, sms
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.sorting import PageSizeParam, SortParam, apply_sort
from app.modules.admin.audit import audit
from app.modules.admin.deps import SuperAdmin, SupportAdmin
from app.modules.auth.deps import SessionDep
from app.modules.monitoring.models import EmailLog
from app.modules.notifications import templates
from app.modules.notifications.models import SmsLog

router = APIRouter(prefix="/admin/emails", tags=["saas admin"])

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
    page_size: PageSizeParam = 50,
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
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    since = datetime.now(UTC) - timedelta(days=7)
    counts = await session.execute(
        select(EmailLog.status, func.count()).where(EmailLog.created_at >= since).group_by(EmailLog.status)
    )
    return EmailPage(
        items=[EmailRow.model_validate(row) for row in rows],
        total=total,
        page=page,
        pages=max(1, math.ceil(total / page_size)),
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


# ---- templates ----


@router.get("/templates", response_model=list[templates.TemplateOut])
async def template_list(_: SupportAdmin, session: SessionDep) -> list[templates.TemplateOut]:
    """Every email the app sends that admins can reword, with its placeholders."""
    return await templates.list_templates(session)


@router.put("/templates/{key}", response_model=templates.TemplateOut)
async def template_save(
    key: str, data: templates.TemplateUpdate, admin: SuperAdmin, session: SessionDep
) -> templates.TemplateOut:
    out = await templates.save(session, admin.name, key, data)
    audit(session, admin, "changed_email_template", out.label)
    await session.commit()
    return out


@router.delete("/templates/{key}", response_model=templates.TemplateOut)
async def template_reset(key: str, admin: SuperAdmin, session: SessionDep) -> templates.TemplateOut:
    """Back to the built-in wording."""
    out = await templates.reset(session, key)
    audit(session, admin, "reset_email_template", out.label)
    await session.commit()
    return out


@router.post("/templates/{key}/preview", response_model=templates.Preview)
async def template_preview(key: str, data: templates.TemplateUpdate, _: SupportAdmin) -> templates.Preview:
    """The email with sample values, as text and as the themed HTML. Not saved."""
    return templates.preview(key, data)


@router.post("/templates/{key}/test", response_model=EmailRow)
async def template_test(
    key: str, data: templates.TemplateUpdate, admin: SuperAdmin, session: SessionDep
) -> EmailRow:
    """Send this wording (with sample values) to me."""
    templates.check(key, data)
    shown = templates.preview(key, data)
    await mailer.send_email(admin.email, f"[Test] {shown.subject}", shown.body)
    row = await session.scalar(
        select(EmailLog).where(EmailLog.to == admin.email).order_by(EmailLog.created_at.desc()).limit(1)
    )
    assert row is not None
    return EmailRow.model_validate(row)


# ---- SMS ----


class SmsRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    to: str
    body: str
    status: str
    error: str | None


class SmsSetup(BaseModel):
    configured: bool
    sender: str | None
    account_set: bool


class SmsPage(BaseModel):
    setup: SmsSetup
    items: list[SmsRow]


class TestSms(BaseModel):
    to: str = Field(min_length=7, max_length=20)


def sms_setup() -> SmsSetup:
    settings = get_settings()
    return SmsSetup(
        configured=sms.is_configured(),
        sender=settings.sms_from or None,
        account_set=bool(settings.twilio_account_sid),
    )


@router.get("/sms", response_model=SmsPage)
async def sms_log(_: SupportAdmin, session: SessionDep) -> SmsPage:
    """SMS setup (never the token) and the last 100 SMS."""
    rows = await session.scalars(select(SmsLog).order_by(SmsLog.created_at.desc()).limit(100))
    return SmsPage(setup=sms_setup(), items=[SmsRow.model_validate(r) for r in rows])


@router.post("/sms/test", response_model=SmsRow)
async def sms_test(data: TestSms, admin: SuperAdmin, session: SessionDep) -> SmsRow:
    number = sms.normalize(data.to)
    if number is None:
        raise AppError(422, "bad_phone", "Enter a US number like (202) 555-0101, or +country code.")
    await sms.send_sms(number, f"OpalPOS test SMS from {admin.name}. If you got this, SMS works.")
    audit(session, admin, "sent_test_sms", number)
    await session.commit()
    row = await session.scalar(
        select(SmsLog).where(SmsLog.to == number).order_by(SmsLog.created_at.desc()).limit(1)
    )
    assert row is not None
    return SmsRow.model_validate(row)


async def delete_old(session: AsyncSession) -> int:
    from app.modules.privacy.retention import get_retention

    days = (await get_retention(session)).email_log_days
    cutoff = datetime.now(UTC) - timedelta(days=days)
    result = await session.execute(delete(EmailLog).where(EmailLog.created_at < cutoff))
    texts = await session.execute(delete(SmsLog).where(SmsLog.created_at < cutoff))
    return int(result.rowcount or 0) + int(texts.rowcount or 0)  # type: ignore[attr-defined]
