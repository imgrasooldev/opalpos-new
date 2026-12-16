"""Privacy: a shop's customer data requests, and Admin → Privacy."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.modules.admin.deps import CurrentAdmin, SuperAdmin, SupportAdmin
from app.modules.auth.deps import SessionDep
from app.modules.auth.models import User
from app.modules.customers.service import get_customer
from app.modules.privacy import service
from app.modules.privacy.retention import Retention, save_retention
from app.modules.team.permissions import allowed

router = APIRouter(tags=["privacy"])

# Seeing or deleting everything about a person is for people who may delete customers.
Privacy = Annotated[User, allowed("customers.delete")]


@router.get("/customers/{customer_id}/privacy-export")
async def customer_export(customer_id: uuid.UUID, user: Privacy, session: SessionDep) -> Response:
    """A JSON file with everything OpalPOS holds about the customer (a "right to know" request)."""
    customer = await get_customer(session, user, customer_id)
    body = await service.customer_export(session, user, customer)
    return Response(
        content=body,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="customer-data.json"'},
    )


@router.post("/customers/{customer_id}/privacy-delete", status_code=status.HTTP_204_NO_CONTENT)
async def customer_delete(customer_id: uuid.UUID, user: Privacy, session: SessionDep) -> Response:
    """Delete the customer and their personal details for good (a "right to delete" request)."""
    customer = await get_customer(session, user, customer_id)
    await service.customer_delete(session, user, customer)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/privacy-requests", response_model=list[service.ShopRequest])
async def shop_requests(user: Privacy, session: SessionDep) -> list[service.ShopRequest]:
    """The shop's record of privacy requests (kept 24 months)."""
    return await service.shop_requests(session, user)


# ---- admin ----


@router.get("/admin/privacy", response_model=service.PrivacyPage)
async def privacy(
    _: CurrentAdmin,
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=1000)] = 25,
    show: service.Show = "all",
    q: Annotated[str, Query(max_length=100)] = "",
) -> service.PrivacyPage:
    return await service.privacy_page(session, page=page, page_size=page_size, show=show, q=q)


@router.post(
    "/admin/privacy/requests", response_model=service.RequestRow, status_code=status.HTTP_201_CREATED
)
async def log_request(
    data: service.RequestIn, admin: SupportAdmin, session: SessionDep
) -> service.RequestRow:
    """A request that reached OpalPOS directly. It is due in 45 days."""
    return await service.log_request(session, admin, data)


@router.post("/admin/privacy/requests/{request_id}", response_model=service.RequestRow)
async def close_request(
    request_id: uuid.UUID, data: service.Decision, admin: SupportAdmin, session: SessionDep
) -> service.RequestRow:
    return await service.decide(session, admin, request_id, data)


@router.put("/admin/privacy/retention", response_model=Retention)
async def retention(data: Retention, admin: SuperAdmin, session: SessionDep) -> Retention:
    return await save_retention(session, admin, data)
