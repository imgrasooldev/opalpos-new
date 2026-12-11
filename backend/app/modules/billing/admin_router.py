"""SaaS admin: manual billing (invoices and payments)."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status

from app.core.sorting import SortParam
from app.modules.admin.deps import BillingAdmin, SuperAdmin
from app.modules.auth.deps import SessionDep
from app.modules.billing import invoices
from app.modules.billing.schemas import (
    BillingOverview,
    InvoiceCreate,
    InvoiceOut,
    InvoicePage,
    InvoiceRun,
    InvoiceRunOut,
    PaymentCreate,
    PaymentOut,
    PaymentPage,
)

router = APIRouter(prefix="/admin/billing", tags=["saas admin"])


@router.get("", response_model=BillingOverview)
async def overview(_: BillingAdmin, session: SessionDep) -> BillingOverview:
    """Money owed, overdue, and collected this month."""
    return await invoices.overview(session)


@router.get("/invoices", response_model=InvoicePage)
async def list_invoices(
    _: BillingAdmin,
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    status: Literal["open", "overdue", "paid", "void"] | None = None,
    business_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort: SortParam = None,
) -> InvoicePage:
    return await invoices.list_invoices(
        session, page=page, status=status, business_id=business_id, q=q, sort=sort
    )


@router.post("/invoices", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
async def create_invoice(data: InvoiceCreate, admin: BillingAdmin, session: SessionDep) -> InvoiceOut:
    """One invoice. With no amount: the shop's plan price for the month."""
    return await invoices.create_invoice(session, admin, data)


@router.post("/invoices/run", response_model=InvoiceRunOut)
async def run_month(data: InvoiceRun, admin: BillingAdmin, session: SessionDep) -> InvoiceRunOut:
    """Invoice every paying shop for a month. Safe to run twice: shops already billed are skipped."""
    return await invoices.run_month(session, admin, data)


@router.post("/invoices/{invoice_id}/void", response_model=InvoiceOut)
async def void_invoice(invoice_id: uuid.UUID, admin: BillingAdmin, session: SessionDep) -> InvoiceOut:
    return await invoices.void_invoice(session, admin, invoice_id)


@router.get("/payments", response_model=PaymentPage)
async def list_payments(
    _: BillingAdmin,
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    business_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort: SortParam = None,
) -> PaymentPage:
    return await invoices.list_payments(session, page=page, business_id=business_id, q=q, sort=sort)


@router.post("/payments", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
async def record_payment(data: PaymentCreate, admin: BillingAdmin, session: SessionDep) -> PaymentOut:
    """Money received by card, ACH, check or cash. With an invoice: marks it paid once covered."""
    return await invoices.record_payment(session, admin, data)


@router.delete("/payments/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_payment(payment_id: uuid.UUID, admin: SuperAdmin, session: SessionDep) -> None:
    """Undo a payment recorded by mistake (super admins only)."""
    await invoices.delete_payment(session, admin, payment_id)
