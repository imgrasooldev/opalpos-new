"""Privacy requests (CCPA / state privacy laws) and the data retention page.

A shop's customer can ask the shop to see or delete their data; the shop does it from the
customer's page (Download data / Delete personal data) and it is recorded here. Requests that reach
OpalPOS directly (email, phone) are logged by an admin and must be answered within 45 days.
Records are kept 24 months with the person's details masked.
"""

import json
import re
import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.admin.models import AdminRole, PlatformAdmin
from app.modules.auth.models import User
from app.modules.business.models import Business
from app.modules.customers.models import Customer
from app.modules.monitoring.models import JobRun
from app.modules.privacy.models import DataRequest
from app.modules.privacy.retention import REQUEST_KEEP_DAYS, Retention, cutoff, get_retention

Kind = Literal["access", "delete", "correct", "opt_out"]
Status = Literal["open", "done", "denied"]
DUE_DAYS = 45
REMIND_DAYS = 7
KIND_LABELS = {
    "access": "See their data",
    "delete": "Delete their data",
    "correct": "Correct their data",
    "opt_out": "Opt out of sale/sharing",
}


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    name, domain = email.split("@", 1)
    return f"{name[:1]}***@{domain}"


def mask_person(first: str | None, last: str | None, email: str | None, phone: str | None) -> str:
    """ "M. L., m***@gmail.com" — enough to find the request again, not enough to identify them."""
    initials = " ".join(f"{p.strip()[0].upper()}." for p in (first, last) if p and p.strip())
    digits = re.sub(r"\D", "", phone or "")
    contact = mask_email(email) or (f"***-{digits[-4:]}" if digits else None)
    return ", ".join(x for x in (initials, contact) if x) or "Customer"


# ---------- shop: a customer's data ----------


async def customer_export(session: AsyncSession, user: User, customer: Customer) -> bytes:
    """Everything OpalPOS holds about this customer, as JSON, and the request is recorded."""
    from app.modules.customers.service import customer_out

    out = await customer_out(session, customer)
    business = await session.get(Business, user.business_id)
    data = {
        "exported_at": datetime.now(UTC).isoformat(),
        "shop": business.name if business else None,
        "customer": json.loads(out.model_dump_json()),
    }
    _record_shop(session, user, business, customer, "access")
    await session.commit()
    return json.dumps(data, indent=2).encode()


async def customer_delete(session: AsyncSession, user: User, customer: Customer) -> None:
    """Delete the customer and their personal details for good, and record the request."""
    from app.modules.customers.service import delete_customers

    business = await session.get(Business, user.business_id)
    _record_shop(session, user, business, customer, "delete")
    await session.flush()
    await delete_customers(session, user, [customer.id])  # commits


def _record_shop(
    session: AsyncSession, user: User, business: Business | None, customer: Customer, kind: Kind
) -> None:
    now = datetime.now(UTC)
    session.add(
        DataRequest(
            business_id=user.business_id,
            shop_name=business.name if business else None,
            kind=kind,
            subject=mask_person(customer.first_name, customer.last_name, customer.email, customer.phone),
            source="shop",
            status="done",
            received_at=now,
            due_at=now + timedelta(days=DUE_DAYS),
            completed_at=now,
            handled_by=f"{user.name} (shop)",
        )
    )


class ShopRequest(BaseModel):
    id: uuid.UUID
    kind: Kind
    subject: str
    status: Status
    received_at: datetime
    completed_at: datetime | None
    handled_by: str | None


async def shop_requests(session: AsyncSession, user: User) -> list[ShopRequest]:
    rows = await session.scalars(
        select(DataRequest)
        .where(DataRequest.business_id == user.business_id)
        .order_by(DataRequest.received_at.desc())
        .limit(200)
    )
    return [
        ShopRequest(
            id=r.id,
            kind=r.kind,
            subject=r.subject,
            status=r.status,
            received_at=_utc(r.received_at),
            completed_at=_utc(r.completed_at) if r.completed_at else None,
            handled_by=r.handled_by,
        )
        for r in rows
    ]


# ---------- admin ----------


class RequestIn(BaseModel):
    kind: Kind
    subject: str = Field(
        min_length=2, max_length=200, description="Who asked; masked when saved if it is an email"
    )
    shop: str | None = Field(default=None, max_length=150, description="The shop's web address or exact name")
    received_on: date | None = None
    note: str | None = Field(default=None, max_length=500)


class Decision(BaseModel):
    action: Literal["done", "deny"]
    note: str | None = Field(default=None, max_length=500)


class RequestRow(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID | None
    shop_name: str | None
    kind: Kind
    subject: str
    source: str
    status: Status
    received_at: datetime
    due_at: datetime
    completed_at: datetime | None
    handled_by: str | None
    note: str | None
    overdue: bool
    days_left: int | None


class RetentionRow(BaseModel):
    key: str
    label: str
    keep: str
    editable: bool
    last_run: datetime | None = None
    last_detail: str | None = None


class PrivacyPage(BaseModel):
    items: list[RequestRow]
    total: int
    page: int
    page_size: int
    counts: dict[str, int]
    retention: Retention
    retention_rows: list[RetentionRow]
    due_days: int = DUE_DAYS


Show = Literal["all", "open", "overdue", "done", "denied"]


def _row(r: DataRequest, now: datetime) -> RequestRow:
    due = _utc(r.due_at)
    is_open = r.status == "open"
    return RequestRow(
        id=r.id,
        business_id=r.business_id,
        shop_name=r.shop_name,
        kind=r.kind,
        subject=r.subject,
        source=r.source,
        status=r.status,
        received_at=_utc(r.received_at),
        due_at=due,
        completed_at=_utc(r.completed_at) if r.completed_at else None,
        handled_by=r.handled_by,
        note=r.note,
        overdue=is_open and due < now,
        days_left=(due - now).days if is_open else None,
    )


async def _retention_rows(session: AsyncSession, keep: Retention) -> list[RetentionRow]:
    from app.core.config import get_settings

    runs = {r.name: r for r in await session.scalars(select(JobRun))}

    def run(name: str) -> dict[str, object]:
        job = runs.get(name)
        return {
            "last_run": _utc(job.last_finished_at) if job and job.last_finished_at else None,
            "last_detail": job.last_detail if job else None,
        }

    return [
        RetentionRow(
            key="shop_data",
            label="Shop data (products, stock, customers, staff)",
            keep="While the shop is open; deleted after a closed shop's grace period",
            editable=False,
            **run("delete_closed_shops"),
        ),
        RetentionRow(
            key="backups",
            label="Nightly server backups",
            keep=f"{get_settings().backup_keep_days} days",
            editable=False,
        ),
        RetentionRow(
            key="login_history_days",
            label="Login history (shops and admins)",
            keep=f"{keep.login_history_days} days",
            editable=True,
            **run("delete_old_logins"),
        ),
        RetentionRow(
            key="email_log_days",
            label="Email and SMS log",
            keep=f"{keep.email_log_days} days",
            editable=True,
            **run("delete_old_errors"),
        ),
        RetentionRow(
            key="error_report_days",
            label="Error reports",
            keep=f"{keep.error_report_days} days",
            editable=True,
            **run("delete_old_errors"),
        ),
        RetentionRow(
            key="read_notification_days",
            label="Read notifications",
            keep=f"{keep.read_notification_days} days",
            editable=True,
            **run("delete_old_notifications"),
        ),
        RetentionRow(
            key="survey_answer_days",
            label="Feedback survey answers",
            keep=f"{keep.survey_answer_days} days",
            editable=True,
            **run("privacy_tasks"),
        ),
        RetentionRow(
            key="data_requests",
            label="Privacy request records (details masked)",
            keep="24 months (required)",
            editable=False,
            **run("privacy_tasks"),
        ),
        RetentionRow(
            key="audit_log",
            label="Admin audit log",
            keep="Kept for good (security record)",
            editable=False,
        ),
    ]


async def privacy_page(
    session: AsyncSession, *, page: int = 1, page_size: int = 25, show: Show = "all", q: str = ""
) -> PrivacyPage:
    now = datetime.now(UTC)
    query = select(DataRequest)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.where(DataRequest.shop_name.ilike(like) | DataRequest.subject.ilike(like))
    if show in ("open", "done", "denied"):
        query = query.where(DataRequest.status == show)
    elif show == "overdue":
        query = query.where(DataRequest.status == "open", DataRequest.due_at < now)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        query.order_by(
            (DataRequest.status == "open").desc(), DataRequest.due_at.asc(), DataRequest.received_at.desc()
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    status_counts = dict(
        (await session.execute(select(DataRequest.status, func.count()).group_by(DataRequest.status))).all()
    )
    overdue = await session.scalar(
        select(func.count())
        .select_from(DataRequest)
        .where(DataRequest.status == "open", DataRequest.due_at < now)
    )
    keep = await get_retention(session)
    return PrivacyPage(
        items=[_row(r, now) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        counts={
            "all": sum(status_counts.values()),
            "open": status_counts.get("open", 0),
            "overdue": int(overdue or 0),
            "done": status_counts.get("done", 0),
            "denied": status_counts.get("denied", 0),
        },
        retention=keep,
        retention_rows=await _retention_rows(session, keep),
    )


async def log_request(session: AsyncSession, admin: PlatformAdmin, data: RequestIn) -> RequestRow:
    from app.modules.admin.audit import audit

    business = None
    if data.shop and data.shop.strip():
        name = data.shop.strip()
        business = await session.scalar(
            select(Business).where(
                (Business.slug == name.lower()) | (func.lower(Business.name) == name.lower())
            )
        )
        if business is None:
            raise AppError(422, "shop_not_found", f'No shop with the web address or name "{name}".')
    received = datetime.combine(data.received_on or datetime.now(UTC).date(), time(12), UTC)
    if received > datetime.now(UTC) + timedelta(days=1):
        raise AppError(422, "future_date", "The received date can't be in the future.")
    subject = data.subject.strip()
    if "@" in subject and " " not in subject:
        subject = mask_email(subject) or subject
    request = DataRequest(
        business_id=business.id if business else None,
        shop_name=business.name if business else None,
        kind=data.kind,
        subject=subject,
        source="admin",
        status="open",
        received_at=received,
        due_at=received + timedelta(days=DUE_DAYS),
        handled_by=admin.name,
        note=(data.note or "").strip() or None,
    )
    session.add(request)
    audit(session, admin, "logged_privacy_request", f"{KIND_LABELS[data.kind]}: {subject}", business)
    await session.commit()
    return _row(request, datetime.now(UTC))


async def decide(
    session: AsyncSession, admin: PlatformAdmin, request_id: uuid.UUID, data: Decision
) -> RequestRow:
    from app.modules.admin.audit import audit

    request = await session.get(DataRequest, request_id)
    if request is None:
        raise AppError(404, "not_found", "Request not found.")
    if request.status != "open":
        raise AppError(409, "already_closed", "This request is already closed.")
    if data.action == "deny" and not (data.note or "").strip():
        raise AppError(
            422, "reason_needed", "Say why it was denied (for example: could not verify the person)."
        )
    request.status = "done" if data.action == "done" else "denied"
    request.completed_at = datetime.now(UTC)
    request.handled_by = admin.name
    if data.note and data.note.strip():
        request.note = data.note.strip()
    business = await session.get(Business, request.business_id) if request.business_id else None
    audit(session, admin, f"closed_privacy_request_{request.status}", request.subject, business)
    await session.commit()
    return _row(request, datetime.now(UTC))


# ---------- nightly ----------


async def daily(session: AsyncSession) -> str:
    from app.modules.feedback.models import NpsResponse
    from app.modules.notifications.service import notify_admins

    keep = await get_retention(session)
    answers = await session.execute(
        delete(NpsResponse).where(NpsResponse.created_at < cutoff(keep.survey_answer_days))
    )
    old = await session.execute(
        delete(DataRequest).where(DataRequest.received_at < cutoff(REQUEST_KEEP_DAYS))
    )
    soon = list(
        await session.scalars(
            select(DataRequest).where(
                DataRequest.status == "open",
                DataRequest.due_at < datetime.now(UTC) + timedelta(days=REMIND_DAYS),
            )
        )
    )
    for request in soon:
        late = _utc(request.due_at) < datetime.now(UTC)
        await notify_admins(
            session,
            (AdminRole.SuperAdmin, AdminRole.Support),
            kind="privacy",
            title=("Overdue: " if late else "Due soon: ") + f"privacy request from {request.subject}",
            body=f"{KIND_LABELS[request.kind]}. Due {_utc(request.due_at):%B %d, %Y}.",
            link="/admin/privacy",
            level="warning",
            key=f"privacy:{request.id}:{'late' if late else 'soon'}",
        )
    await session.commit()
    return (
        f"Deleted {getattr(answers, 'rowcount', 0) or 0} old survey answers and "
        f"{getattr(old, 'rowcount', 0) or 0} request records; {len(soon)} requests due within {REMIND_DAYS} days"
    )
