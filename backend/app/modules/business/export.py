"""A shop's data as a ZIP of CSV files: for the owner (Settings) and for SaaS admins.

Never in the ZIP: password hashes, PINs, sign-in tokens. Internal support notes only for admins.
"""

import io
import uuid
import zipfile
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.csvsafe import SafeWriter
from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.billing.models import Invoice, Payment, Plan
from app.modules.business.models import Branch, Business
from app.modules.support.models import Ticket, TicketMessage

README = """OpalPOS data export
====================

Shop: {name}
Made: {made} (UTC)

business.csv         the shop's details and plan
branches.csv         branches
users.csv            staff accounts (no passwords)
tickets.csv          support tickets
ticket_messages.csv  messages in those tickets
invoices.csv         OpalPOS bills
payments.csv         payments to OpalPOS

Money is in US dollars. Times are UTC.
"""


def _csv(header: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    out = io.StringIO()
    writer = SafeWriter(out)
    writer.writerow(header)
    for row in rows:
        writer.writerow(["" if value is None else _text(value) for value in row])
    return out.getvalue()


def _text(value: object) -> str:
    if isinstance(value, datetime):
        stamp = value if value.tzinfo else value.replace(tzinfo=UTC)
        return stamp.astimezone(UTC).isoformat(timespec="seconds")
    return str(value)


def _dollars(cents: int) -> str:
    return f"{cents / 100:.2f}"


def file_name(business: Business) -> str:
    return f"opalpos-{business.slug}-{datetime.now(UTC):%Y-%m-%d}.zip"


async def export_zip(session: AsyncSession, business_id: uuid.UUID, *, include_internal: bool) -> bytes:
    business = await session.get(Business, business_id)
    if business is None:
        raise AppError(404, "not_found", "Business not found.")
    plan = await session.get(Plan, business.plan_id) if business.plan_id else None
    files: dict[str, str] = {
        "README.txt": README.format(name=business.name, made=f"{datetime.now(UTC):%Y-%m-%d %H:%M}"),
        "business.csv": _csv(
            [
                "id",
                "name",
                "web_address",
                "email",
                "phone",
                "currency",
                "timezone",
                "active",
                "plan",
                "status",
                "trial_ends_at",
                "created_at",
            ],
            [
                [
                    business.id,
                    business.name,
                    business.slug,
                    business.email,
                    business.phone,
                    business.currency,
                    business.timezone,
                    business.is_active,
                    plan.name if plan else None,
                    business.subscription_status,
                    business.trial_ends_at,
                    business.created_at,
                ]
            ],
        ),
    }
    branches = await session.scalars(
        select(Branch).where(Branch.business_id == business.id).order_by(Branch.name)
    )
    files["branches.csv"] = _csv(
        ["id", "name", "address", "active", "created_at"],
        [[b.id, b.name, b.address, b.is_active, b.created_at] for b in branches],
    )
    users = await session.scalars(select(User).where(User.business_id == business.id).order_by(User.name))
    files["users.csv"] = _csv(
        ["id", "name", "username", "email", "phone", "role", "active", "last_login_at", "created_at"],
        [
            [u.id, u.name, u.username, u.email, u.phone, u.role, u.is_active, u.last_login_at, u.created_at]
            for u in users
        ],
    )
    tickets = list(
        await session.scalars(select(Ticket).where(Ticket.business_id == business.id).order_by(Ticket.number))
    )
    files["tickets.csv"] = _csv(
        ["number", "subject", "topic", "priority", "status", "created_at", "closed_at"],
        [[t.number, t.subject, t.category, t.priority, t.status, t.created_at, t.closed_at] for t in tickets],
    )
    numbers = {t.id: t.number for t in tickets}
    messages_query = select(TicketMessage).where(TicketMessage.ticket_id.in_(numbers))
    if not include_internal:
        messages_query = messages_query.where(TicketMessage.internal.is_(False))
    messages = await session.scalars(messages_query.order_by(TicketMessage.created_at))
    header = ["ticket", "from", "name", "created_at", "message"] + (
        ["internal_note"] if include_internal else []
    )
    files["ticket_messages.csv"] = _csv(
        header,
        [
            [numbers[m.ticket_id], m.author_type, m.author_name, m.created_at, m.body]
            + ([m.internal] if include_internal else [])
            for m in messages
        ],
    )
    invoices = list(
        await session.scalars(
            select(Invoice).where(Invoice.business_id == business.id).order_by(Invoice.number)
        )
    )
    files["invoices.csv"] = _csv(
        [
            "number",
            "description",
            "period_start",
            "period_end",
            "amount",
            "paid",
            "status",
            "due_on",
            "paid_at",
        ],
        [
            [
                i.number,
                i.description,
                i.period_start,
                i.period_end,
                _dollars(i.amount_cents),
                _dollars(i.paid_cents),
                i.status,
                i.due_on,
                i.paid_at,
            ]
            for i in invoices
        ],
    )
    invoice_numbers = {i.id: i.number for i in invoices}
    payments = await session.scalars(
        select(Payment).where(Payment.business_id == business.id).order_by(Payment.received_on)
    )
    files["payments.csv"] = _csv(
        ["received_on", "amount", "method", "reference", "invoice"],
        [
            [
                p.received_on,
                _dollars(p.amount_cents),
                p.method,
                p.reference,
                invoice_numbers.get(p.invoice_id) if p.invoice_id else None,
            ]
            for p in payments
        ],
    )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()
