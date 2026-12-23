"""SaaS admin: manual billing (invoices and payments)."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status

from app.core.errors import AppError
from app.core.sorting import PageSizeParam, SortParam
from app.modules.admin.deps import BillingAdmin, SuperAdmin
from app.modules.auth.deps import SessionDep
from app.modules.billing import discounts, invoices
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
from app.modules.business.models import Business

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
    page_size: PageSizeParam = 50,
    status: Literal["open", "overdue", "paid", "void"] | None = None,
    business_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort: SortParam = None,
) -> InvoicePage:
    return await invoices.list_invoices(
        session, page=page, page_size=page_size, status=status, business_id=business_id, q=q, sort=sort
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
    page_size: PageSizeParam = 50,
    business_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort: SortParam = None,
) -> PaymentPage:
    return await invoices.list_payments(
        session, page=page, page_size=page_size, business_id=business_id, q=q, sort=sort
    )


@router.post("/payments", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
async def record_payment(data: PaymentCreate, admin: BillingAdmin, session: SessionDep) -> PaymentOut:
    """Money received by card, ACH, check or cash. With an invoice: marks it paid once covered."""
    return await invoices.record_payment(session, admin, data)


@router.delete("/payments/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_payment(payment_id: uuid.UUID, admin: SuperAdmin, session: SessionDep) -> None:
    """Undo a payment recorded by mistake (super admins only)."""
    await invoices.delete_payment(session, admin, payment_id)


@router.post("/payments/{payment_id}/refunds", response_model=discounts.RefundOut, status_code=201)
async def refund_payment(
    payment_id: uuid.UUID, data: discounts.RefundCreate, admin: BillingAdmin, session: SessionDep
) -> discounts.RefundOut:
    """Give money back on a payment: to the card / bank, or as OpalPOS credit."""
    return await discounts.refund_payment(session, admin, payment_id, data)


@router.get("/payments/{payment_id}/refunds", response_model=list[discounts.RefundOut])
async def payment_refunds(
    payment_id: uuid.UUID, _: BillingAdmin, session: SessionDep
) -> list[discounts.RefundOut]:
    return await discounts.list_refunds(session, payment_id)


@router.get("/coupons", response_model=list[discounts.CouponOut])
async def list_coupons(_: BillingAdmin, session: SessionDep) -> list[discounts.CouponOut]:
    return await discounts.list_coupons(session)


@router.post("/coupons", response_model=discounts.CouponOut, status_code=201)
async def create_coupon(
    data: discounts.CouponCreate, admin: BillingAdmin, session: SessionDep
) -> discounts.CouponOut:
    return await discounts.create_coupon(session, admin, data)


@router.patch("/coupons/{coupon_id}", response_model=discounts.CouponOut)
async def update_coupon(
    coupon_id: uuid.UUID, data: discounts.CouponUpdate, admin: BillingAdmin, session: SessionDep
) -> discounts.CouponOut:
    return await discounts.update_coupon(session, admin, coupon_id, data)


async def _shop(session: SessionDep, business_id: uuid.UUID) -> Business:
    business = await session.get(Business, business_id)
    if business is None:
        raise AppError(404, "not_found", "Business not found.")
    return business


@router.get("/shops/{business_id}/extras", response_model=discounts.ShopBillingExtras)
async def shop_extras(
    business_id: uuid.UUID, _: BillingAdmin, session: SessionDep
) -> discounts.ShopBillingExtras:
    """The shop's running promo code and its credit balance."""
    return await discounts.extras(session, (await _shop(session, business_id)).id)


@router.post("/shops/{business_id}/discount", response_model=discounts.ShopBillingExtras)
async def apply_coupon(
    business_id: uuid.UUID, data: discounts.ApplyCode, admin: BillingAdmin, session: SessionDep
) -> discounts.ShopBillingExtras:
    return await discounts.admin_apply_code(session, admin, await _shop(session, business_id), data.code)


@router.delete("/shops/{business_id}/discount", response_model=discounts.ShopBillingExtras)
async def remove_coupon(
    business_id: uuid.UUID, admin: BillingAdmin, session: SessionDep
) -> discounts.ShopBillingExtras:
    return await discounts.end_discount(session, admin, await _shop(session, business_id))


@router.post("/shops/{business_id}/credit", response_model=discounts.ShopBillingExtras)
async def change_credit(
    business_id: uuid.UUID, data: discounts.CreditCreate, admin: BillingAdmin, session: SessionDep
) -> discounts.ShopBillingExtras:
    """+ adds credit (used on the next invoices), - takes it away."""
    return await discounts.add_credit(session, admin, await _shop(session, business_id), data)
