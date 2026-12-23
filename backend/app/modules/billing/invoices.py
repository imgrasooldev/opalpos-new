"""Manual billing: admins write invoices and record payments (card, ACH, check, cash). Stripe can sit on top later."""

import calendar
import math
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.sorting import apply_sort
from app.modules.addons.models import BusinessAddon
from app.modules.addons.service import charges as addon_charges
from app.modules.admin.audit import audit
from app.modules.admin.models import AdminRole, PlatformAdmin
from app.modules.billing import discounts, history
from app.modules.billing.models import (
    CreditEntry,
    Invoice,
    InvoiceStatus,
    Payment,
    PaymentMethod,
    Plan,
    SubscriptionStatus,
)
from app.modules.billing.schemas import (
    AgingBucket,
    BillingOverview,
    InvoiceCreate,
    InvoiceOut,
    InvoicePage,
    InvoiceRun,
    InvoiceRunOut,
    MonthCents,
    PaymentCreate,
    PaymentOut,
    PaymentPage,
    ShopInvoice,
)
from app.modules.business.models import Business
from app.modules.notifications.service import Outbox, notify_admins, notify_owners

METHOD_LABELS = {
    "card": "card",
    "ach": "ACH",
    "check": "check",
    "cash": "cash",
    "credit": "OpalPOS credit",
    "other": "other",
}


def today() -> date:
    return datetime.now(UTC).date()


def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def month_bounds(day: date) -> tuple[date, date]:
    first = day.replace(day=1)
    return first, first.replace(day=calendar.monthrange(first.year, first.month)[1])


def _last_months(day: date, count: int) -> list[str]:
    """ "YYYY-MM" for the last `count` months up to and including `day`'s month, oldest first."""
    year, month = day.year, day.month
    keys = []
    for _ in range(count):
        keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return keys[::-1]


def is_overdue(invoice: Invoice, on: date | None = None) -> bool:
    return invoice.status == InvoiceStatus.Open and invoice.due_on < (on or today())


def invoice_out(invoice: Invoice) -> InvoiceOut:
    return InvoiceOut.model_validate(invoice).model_copy(update={"overdue": is_overdue(invoice)})


async def _next_number(session: AsyncSession) -> str:
    count = await session.scalar(select(func.count(Invoice.id))) or 0
    number = 1001 + count
    while await session.scalar(select(Invoice.id).where(Invoice.number == f"INV-{number}")):
        number += 1
    return f"INV-{number}"


async def _get_business(session: AsyncSession, business_id: uuid.UUID) -> Business:
    business = await session.get(Business, business_id)
    if business is None:
        raise AppError(404, "not_found", "Business not found.")
    return business


async def _get_invoice(session: AsyncSession, invoice_id: uuid.UUID) -> Invoice:
    invoice = await session.get(Invoice, invoice_id)
    if invoice is None:
        raise AppError(404, "not_found", "Invoice not found.")
    return invoice


async def _new_invoice(
    session: AsyncSession,
    admin: PlatformAdmin,
    business: Business,
    *,
    amount_cents: int | None,
    description: str | None,
    period_start: date | None,
    period_end: date | None,
    due_on: date,
    notes: str | None = None,
) -> Invoice:
    plan = await session.get(Plan, business.plan_id) if business.plan_id else None
    discount_cents, discount_code = 0, None
    extras: list[tuple[str, int]] = []
    if amount_cents is None:
        plan_cents = plan.price_monthly_cents if plan else 0
        # Paid add-ons the shop has on are added to the plan price.
        extras = await addon_charges(session, business.id)
        if plan_cents <= 0 and not extras:
            raise AppError(422, "amount_needed", "This shop has no paid plan or add-ons. Enter an amount.")
        # Plan price: a running promo code takes its part off (and counts one month).
        if plan_cents > 0:
            discount_cents, discount_code = await discounts.discount_for(session, business.id, plan_cents)
        amount_cents = plan_cents - discount_cents + sum(cents for _, cents in extras)
    if period_start and period_end and period_end < period_start:
        raise AppError(422, "bad_period", "The period ends before it starts.")
    if not description:
        label = plan.name if plan else "OpalPOS"
        description = f"{label} plan" + "".join(f" + {name}" for name, _ in extras)
        if period_start:
            description += f", {period_start:%B %Y}"
    invoice = Invoice(
        number=await _next_number(session),
        business_id=business.id,
        business_name=business.name,
        plan_name=plan.name if plan else None,
        description=description.strip(),
        period_start=period_start,
        period_end=period_end,
        amount_cents=amount_cents,
        discount_cents=discount_cents,
        discount_code=discount_code,
        paid_cents=0,
        status=InvoiceStatus.Open if amount_cents > 0 else InvoiceStatus.Paid,
        paid_at=None if amount_cents > 0 else datetime.now(UTC),
        due_on=due_on,
        notes=notes,
        created_by=admin.name,
    )
    session.add(invoice)
    await session.flush()
    await discounts.use_credit(session, invoice, admin.name)
    return invoice


async def create_invoice(session: AsyncSession, admin: PlatformAdmin, data: InvoiceCreate) -> InvoiceOut:
    business = await _get_business(session, data.business_id)
    start, end = data.period_start, data.period_end
    if start is None and end is None and data.amount_cents is None:
        start, end = month_bounds(today())
    elif start is not None and end is None:
        end = month_bounds(start)[1] if start.day == 1 else start + timedelta(days=30)
    invoice = await _new_invoice(
        session,
        admin,
        business,
        amount_cents=data.amount_cents,
        description=data.description,
        period_start=start,
        period_end=end,
        due_on=data.due_on or today() + timedelta(days=7),
        notes=data.notes,
    )
    audit(session, admin, "created_invoice", f"{invoice.number}: {money(invoice.amount_cents)}", business)
    await notify_owners(
        session,
        business.id,
        kind="invoice",
        title=f"New invoice {invoice.number}: {money(invoice.amount_cents)}",
        body=f"{invoice.description}. Due {invoice.due_on:%b %d, %Y}.",
        link="/settings/plan",
    )
    await session.commit()
    return invoice_out(invoice)


async def run_month(session: AsyncSession, admin: PlatformAdmin, data: InvoiceRun) -> InvoiceRunOut:
    """Invoice every paying shop for the month. Shops that already have a bill for it are skipped."""
    if data.month:
        year, month = (int(part) for part in data.month.split("-"))
        start, end = month_bounds(date(year, month, 1))
    else:
        start, end = month_bounds(today())
    paid_addon = select(BusinessAddon.business_id).where(BusinessAddon.is_on, BusinessAddon.free.is_(False))
    shops = await session.execute(
        select(Business, Plan)
        .outerjoin(Plan, Plan.id == Business.plan_id)
        .where(
            Business.is_active,
            Business.subscription_status.in_([SubscriptionStatus.Active, SubscriptionStatus.PastDue]),
            or_(Plan.price_monthly_cents > 0, Business.id.in_(paid_addon)),
        )
        .order_by(Business.name)
    )
    billed = set(
        await session.scalars(
            select(Invoice.business_id).where(
                Invoice.period_start == start, Invoice.status != InvoiceStatus.Void
            )
        )
    )
    created = skipped = 0
    due_on = today() + timedelta(days=data.due_in_days)
    for business, plan in shops.all():
        if (plan is None or plan.price_monthly_cents <= 0) and not await addon_charges(session, business.id):
            continue
        if business.id in billed:
            skipped += 1
            continue
        invoice = await _new_invoice(
            session,
            admin,
            business,
            amount_cents=None,
            description=None,
            period_start=start,
            period_end=end,
            due_on=due_on,
        )
        await notify_owners(
            session,
            business.id,
            kind="invoice",
            title=f"New invoice {invoice.number}: {money(invoice.amount_cents)}",
            body=f"{invoice.description}. Due {invoice.due_on:%b %d, %Y}.",
            link="/settings/plan",
        )
        created += 1
    audit(session, admin, "ran_invoices", f"{start:%B %Y}: {created} made, {skipped} already billed")
    await session.commit()
    return InvoiceRunOut(created=created, skipped=skipped)


async def void_invoice(session: AsyncSession, admin: PlatformAdmin, invoice_id: uuid.UUID) -> InvoiceOut:
    invoice = await _get_invoice(session, invoice_id)
    if invoice.status == InvoiceStatus.Void:
        return invoice_out(invoice)
    if invoice.paid_cents > 0:
        raise AppError(409, "has_payments", "This invoice has payments. Remove them first.")
    invoice.status = InvoiceStatus.Void
    business = await session.get(Business, invoice.business_id) if invoice.business_id else None
    audit(session, admin, "voided_invoice", f"{invoice.number}: {money(invoice.amount_cents)}", business)
    await session.commit()
    return invoice_out(invoice)


async def list_invoices(
    session: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 50,
    status: str | None = None,
    business_id: uuid.UUID | None = None,
    q: str | None = None,
    sort: str | None = None,
) -> InvoicePage:
    query = select(Invoice)
    if status == "overdue":
        query = query.where(Invoice.status == InvoiceStatus.Open, Invoice.due_on < today())
    elif status:
        query = query.where(Invoice.status == status)
    if business_id:
        query = query.where(Invoice.business_id == business_id)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(Invoice.business_name.ilike(like) | Invoice.number.ilike(like))
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        apply_sort(
            query,
            sort,
            {
                "number": Invoice.number,
                "shop": func.lower(Invoice.business_name),
                "amount": Invoice.amount_cents,
                "due": Invoice.due_on,
                "status": Invoice.status,
                "created": Invoice.created_at,
            },
            "-created",
            Invoice.number.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return InvoicePage(
        items=[invoice_out(invoice) for invoice in rows],
        total=total,
        page=page,
        pages=max(1, math.ceil(total / page_size)),
    )


async def _payments_out(session: AsyncSession, payments: list[Payment]) -> list[PaymentOut]:
    ids = {p.invoice_id for p in payments if p.invoice_id}
    numbers: dict[uuid.UUID, str] = {}
    if ids:
        rows = await session.execute(select(Invoice.id, Invoice.number).where(Invoice.id.in_(ids)))
        numbers = {invoice_id: number for invoice_id, number in rows}
    return [
        PaymentOut.model_validate(p).model_copy(
            update={"invoice_number": numbers.get(p.invoice_id) if p.invoice_id else None}
        )
        for p in payments
    ]


async def record_payment(session: AsyncSession, admin: PlatformAdmin, data: PaymentCreate) -> PaymentOut:
    business = await _get_business(session, data.business_id)
    if data.method == "credit":
        raise AppError(
            422, "use_credit", "Credit is used on new invoices by itself. Add credit to the shop instead."
        )
    invoice = None
    if data.invoice_id:
        invoice = await _get_invoice(session, data.invoice_id)
        if invoice.business_id != business.id:
            raise AppError(422, "wrong_invoice", "That invoice belongs to another shop.")
        if invoice.status == InvoiceStatus.Void:
            raise AppError(409, "invoice_void", "That invoice was voided.")
        owed = invoice.amount_cents - invoice.paid_cents
        if data.amount_cents > owed:
            raise AppError(422, "too_much", f"Only {money(owed)} is owed on {invoice.number}.")
    received_on = data.received_on or today()
    # One day of slack: the admin's own date can be ahead of UTC.
    if received_on > today() + timedelta(days=1):
        raise AppError(422, "future_date", "The payment date can't be in the future.")
    payment = Payment(
        business_id=business.id,
        business_name=business.name,
        invoice_id=invoice.id if invoice else None,
        amount_cents=data.amount_cents,
        method=data.method,
        reference=(data.reference or "").strip() or None,
        received_on=received_on,
        notes=data.notes,
        recorded_by=admin.name,
    )
    session.add(payment)
    detail = f"{money(payment.amount_cents)} by {METHOD_LABELS[payment.method]}"
    if invoice:
        invoice.paid_cents += payment.amount_cents
        detail += f" for {invoice.number}"
        if invoice.paid_cents >= invoice.amount_cents:
            invoice.status = InvoiceStatus.Paid
            invoice.paid_at = datetime.now(UTC)
    await session.flush()
    # Paid up: a shop marked "payment due" (or blocked for an unpaid bill) goes back to active.
    if business.subscription_status in (
        SubscriptionStatus.PastDue,
        SubscriptionStatus.Unpaid,
    ) and not await _has_overdue(session, business.id):
        before = await history.snapshot(session, business)
        business.subscription_status = SubscriptionStatus.Active
        await history.record(session, business, before)
        detail += "; status Active"
    audit(session, admin, "recorded_payment", detail, business)
    from app.modules.referrals.service import on_payment

    await on_payment(session, business.id, admin.name)
    await notify_owners(
        session,
        business.id,
        kind="payment",
        title=f"Payment received: {money(payment.amount_cents)}",
        body="Thank you! " + (f"Applied to {invoice.number}." if invoice else "Added to your account."),
        link="/settings/plan",
    )
    await session.commit()
    return (await _payments_out(session, [payment]))[0]


async def _has_overdue(session: AsyncSession, business_id: uuid.UUID) -> bool:
    found = await session.scalar(
        select(Invoice.id).where(
            Invoice.business_id == business_id,
            Invoice.status == InvoiceStatus.Open,
            Invoice.due_on < today(),
        )
    )
    return found is not None


async def delete_payment(session: AsyncSession, admin: PlatformAdmin, payment_id: uuid.UUID) -> None:
    """Undo a payment recorded by mistake. Its invoice is open again if it is no longer covered."""
    payment = await session.get(Payment, payment_id)
    if payment is None:
        raise AppError(404, "not_found", "Payment not found.")
    if payment.refunded_cents > 0:
        raise AppError(409, "has_refunds", "This payment has refunds, so it can't be removed.")
    if payment.method == PaymentMethod.Credit and payment.business_id:
        # Paid from credit: the credit goes back to the shop.
        session.add(
            CreditEntry(
                business_id=payment.business_id,
                amount_cents=payment.amount_cents,
                reason="Credit payment removed",
                created_by=admin.name,
            )
        )
    detail = (
        f"{money(payment.amount_cents)} by {METHOD_LABELS[payment.method]} on {payment.received_on:%b %d, %Y}"
    )
    if payment.invoice_id:
        invoice = await session.get(Invoice, payment.invoice_id)
        if invoice is not None:
            invoice.paid_cents = max(0, invoice.paid_cents - payment.amount_cents)
            if invoice.status == InvoiceStatus.Paid and invoice.paid_cents < invoice.amount_cents:
                invoice.status = InvoiceStatus.Open
                invoice.paid_at = None
            detail += f" for {invoice.number}"
    business = await session.get(Business, payment.business_id) if payment.business_id else None
    audit(session, admin, "removed_payment", detail, business)
    await session.delete(payment)
    await session.commit()


async def list_payments(
    session: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 50,
    business_id: uuid.UUID | None = None,
    q: str | None = None,
    sort: str | None = None,
) -> PaymentPage:
    query = select(Payment)
    if business_id:
        query = query.where(Payment.business_id == business_id)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(Payment.business_name.ilike(like) | Payment.reference.ilike(like))
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = list(
        await session.scalars(
            apply_sort(
                query,
                sort,
                {
                    "received": Payment.received_on,
                    "shop": func.lower(Payment.business_name),
                    "amount": Payment.amount_cents,
                    "method": Payment.method,
                },
                "-received",
                Payment.created_at.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return PaymentPage(
        items=await _payments_out(session, rows),
        total=total,
        page=page,
        pages=max(1, math.ceil(total / page_size)),
    )


async def overview(session: AsyncSession) -> BillingOverview:
    now = today()
    owed = Invoice.amount_cents - Invoice.paid_cents
    open_cents, open_count = (
        await session.execute(
            select(func.coalesce(func.sum(owed), 0), func.count(Invoice.id)).where(
                Invoice.status == InvoiceStatus.Open
            )
        )
    ).one()
    overdue_cents, overdue_count = (
        await session.execute(
            select(func.coalesce(func.sum(owed), 0), func.count(Invoice.id)).where(
                Invoice.status == InvoiceStatus.Open, Invoice.due_on < now
            )
        )
    ).one()
    first, _ = month_bounds(now)
    collected, payments = (
        await session.execute(
            select(func.coalesce(func.sum(Payment.amount_cents), 0), func.count(Payment.id)).where(
                Payment.received_on >= first
            )
        )
    ).one()
    months = _last_months(now, 6)
    since = date.fromisoformat(f"{months[0]}-01")
    collected_map = {m: 0 for m in months}
    for received_on, cents in await session.execute(
        select(Payment.received_on, Payment.amount_cents).where(Payment.received_on >= since)
    ):
        key = f"{received_on:%Y-%m}"
        if key in collected_map:
            collected_map[key] += cents
    billed = {m: 0 for m in months}
    for created_at, cents in await session.execute(
        select(Invoice.created_at, Invoice.amount_cents).where(
            Invoice.status != InvoiceStatus.Void,
            Invoice.created_at >= datetime(since.year, since.month, 1, tzinfo=UTC),
        )
    ):
        key = f"{created_at:%Y-%m}"
        if key in billed:
            billed[key] += cents
    buckets = [("1-30 days", 1, 30), ("31-60 days", 31, 60), ("61-90 days", 61, 90), ("90+ days", 91, None)]
    aging = {label: [0, 0] for label, _, _ in buckets}
    for due_on, amount, paid in await session.execute(
        select(Invoice.due_on, Invoice.amount_cents, Invoice.paid_cents).where(
            Invoice.status == InvoiceStatus.Open, Invoice.due_on < now
        )
    ):
        late = (now - due_on).days
        for label, low, high in buckets:
            if late >= low and (high is None or late <= high):
                aging[label][0] += amount - paid
                aging[label][1] += 1
    return BillingOverview(
        collected_by_month=[MonthCents(month=m, cents=c) for m, c in collected_map.items()],
        billed_by_month=[MonthCents(month=m, cents=c) for m, c in billed.items()],
        aging=[AgingBucket(label=label, cents=v[0], count=v[1]) for label, v in aging.items()],
        open_cents=int(open_cents),
        open_count=int(open_count),
        overdue_cents=int(overdue_cents),
        overdue_count=int(overdue_count),
        collected_this_month_cents=int(collected),
        payments_this_month=int(payments),
    )


async def shop_invoices(session: AsyncSession, business_id: uuid.UUID) -> list[ShopInvoice]:
    rows = await session.scalars(
        select(Invoice)
        .where(Invoice.business_id == business_id, Invoice.status != InvoiceStatus.Void)
        .order_by(Invoice.created_at.desc())
        .limit(24)
    )
    return [ShopInvoice.model_validate(i).model_copy(update={"overdue": is_overdue(i)}) for i in rows]


# Days late at which a "payment due" shop gets a reminder, besides the last notice before blocking.
REMINDER_DAYS = (7, 14)
LAST_NOTICE_DAYS = 7  # days before blocking


async def enforce_overdue(session: AsyncSession) -> str:
    """Hourly: an overdue bill makes the shop "payment due", sends reminders, then blocks it ("unpaid").

    The days come from SaaS admin > Settings. Each message goes once per invoice and stage.
    """
    from app.modules.platform.service import get_platform_settings

    platform = await get_platform_settings(session)
    due_after, block_after = platform.past_due_after_days, platform.block_after_days
    now = today()
    rows = await session.execute(
        select(Invoice, Business)
        .join(Business, Business.id == Invoice.business_id)
        .where(Invoice.status == InvoiceStatus.Open, Invoice.due_on < now, Business.is_active)
        .order_by(Invoice.due_on)  # oldest first: it decides the shop's status
    )
    outbox = Outbox()
    marked = blocked = reminders = 0
    seen: set[uuid.UUID] = set()
    for invoice, business in rows.all():
        if business.id in seen:
            continue
        seen.add(business.id)
        late = (now - invoice.due_on).days
        owed = money(invoice.amount_cents - invoice.paid_cents)
        status = business.subscription_status
        left = max(1, block_after - late)

        if late >= block_after and status in (SubscriptionStatus.Active, SubscriptionStatus.PastDue):
            before = await history.snapshot(session, business)
            business.subscription_status = SubscriptionStatus.Unpaid
            await history.record(session, business, before)
            blocked += 1
            await notify_owners(
                session,
                business.id,
                kind="subscription_unpaid",
                level="warning",
                title="Your shop is paused: bill overdue",
                body=f"{invoice.number} ({owed}) is {late} days late. Pay it and your shop opens again.",
                link="/settings/plan",
                key=f"overdue:{invoice.id}:blocked",
                email=True,
                outbox=outbox,
            )
            await notify_admins(
                session,
                [AdminRole.SuperAdmin, AdminRole.Billing],
                kind="subscription_unpaid",
                level="warning",
                title=f"Blocked for an unpaid bill: {business.name}",
                body=f"{invoice.number} ({owed}) is {late} days late.",
                link=f"/admin/businesses/{business.id}",
                key=f"overdue:{invoice.id}:blocked",
            )
            continue

        if late >= due_after and status == SubscriptionStatus.Active:
            before = await history.snapshot(session, business)
            business.subscription_status = SubscriptionStatus.PastDue
            await history.record(session, business, before)
            status = SubscriptionStatus.PastDue
            marked += 1
            reminders += await notify_owners(
                session,
                business.id,
                kind="payment_due",
                level="warning",
                title=f"Payment due: {invoice.number} ({owed})",
                body=f"It was due {invoice.due_on:%b %d, %Y}. "
                f"Your shop is paused if it is not paid within {left} days.",
                link="/settings/plan",
                key=f"overdue:{invoice.id}:due",
                email=True,
                outbox=outbox,
            )
            continue

        if status != SubscriptionStatus.PastDue:
            continue
        if late >= block_after - LAST_NOTICE_DAYS:
            stage = "last"
        else:
            stage = next((str(d) for d in reversed(REMINDER_DAYS) if late >= d), "")
        if not stage:
            continue
        reminders += await notify_owners(
            session,
            business.id,
            kind="payment_due",
            level="warning",
            title=(
                f"Last notice: pay {invoice.number} ({owed}) within {left} days"
                if stage == "last"
                else f"Reminder: {invoice.number} ({owed}) is {late} days late"
            ),
            body=f"Your shop is paused if it is not paid within {left} days.",
            link="/settings/plan",
            key=f"overdue:{invoice.id}:{stage}",
            email=True,
            outbox=outbox,
        )
    await session.commit()
    await outbox.send()
    return f"{marked} marked payment due, {blocked} blocked, {reminders} reminders"
