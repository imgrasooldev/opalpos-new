import io
import uuid
from typing import Annotated

import segno
from fastapi import APIRouter, Query, Response, status

from app.core.errors import AppError
from app.core.sorting import PageSizeParam
from app.modules.auth.deps import SessionDep
from app.modules.auth.models import User
from app.modules.customers import service, transfer
from app.modules.customers.schemas import (
    BulkResult,
    CustomerBulk,
    CustomerIn,
    CustomerOut,
    CustomerPage,
    GroupIn,
    GroupOut,
    ImportIn,
    ImportResult,
    SignupSettings,
)
from app.modules.team.permissions import allowed, can, needs_password_login

router = APIRouter(tags=["customers"])

View = Annotated[User, allowed("customers.view")]
Add = Annotated[User, allowed("customers.add")]
Edit = Annotated[User, allowed("customers.edit")]
Remove = Annotated[User, allowed("customers.delete")]


# ---------- Groups ----------


@router.get("/customer-groups", response_model=list[GroupOut])
async def list_groups(user: View, session: SessionDep) -> list[GroupOut]:
    return await service.list_groups(session, user)


@router.post("/customer-groups", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
async def create_group(data: GroupIn, user: Edit, session: SessionDep) -> GroupOut:
    return await service.save_group(session, user, data)


@router.patch("/customer-groups/{group_id}", response_model=GroupOut)
async def update_group(group_id: uuid.UUID, data: GroupIn, user: Edit, session: SessionDep) -> GroupOut:
    return await service.save_group(session, user, data, group_id)


@router.delete("/customer-groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(group_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    """Customers stay; they just leave the group."""
    await service.delete_group(session, user, group_id)


# ---------- Customers ----------


@router.get("/customers", response_model=CustomerPage)
async def list_customers(
    user: View,
    session: SessionDep,
    search: Annotated[str | None, Query(max_length=100)] = None,
    group_id: uuid.UUID | None = None,
    marketing: service.Marketing | None = None,
    birthday_month: Annotated[int | None, Query(ge=1, le=12)] = None,
    sort: service.Sort = "name",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: PageSizeParam = 50,
) -> CustomerPage:
    """Search by name, phone (any part of the number), email or company."""
    return await service.list_customers(
        session,
        user,
        search=search,
        group_id=group_id,
        marketing=marketing,
        birthday_month=birthday_month,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.post("/customers", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
async def create_customer(data: CustomerIn, user: Add, session: SessionDep) -> CustomerOut:
    return await service.create_customer(session, user, data)


@router.post("/customers/bulk", response_model=BulkResult)
async def bulk(data: CustomerBulk, user: Edit, session: SessionDep) -> BulkResult:
    """Delete (needs customers.delete) or add to / remove from a group."""
    if data.action == "delete" and not await can(session, user, "customers.delete"):
        raise AppError(403, "forbidden", "You don't have permission to do this.")
    return BulkResult(changed=await service.bulk(session, user, data))


@router.get("/customers/export")
async def export_customers(user: Edit, session: SessionDep) -> Response:
    """Needs customers.edit and a password log-in: the whole list with contact details."""
    needs_password_login(session)
    body = await transfer.export_csv(session, user)
    return Response(
        content="﻿" + body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="customers.csv"'},
    )


@router.post("/customers/import", response_model=ImportResult)
async def import_customers(data: ImportIn, user: Edit, session: SessionDep) -> ImportResult:
    """Needs customers.edit and customers.add. Up to 5,000 rows; a known phone / email updates that customer."""
    if not await can(session, user, "customers.add"):
        raise AppError(403, "forbidden", "You don't have permission to do this.")
    return await transfer.import_csv(session, user, data.csv)


@router.get("/customers/signup-form", response_model=SignupSettings)
async def signup_form(user: View, session: SessionDep) -> SignupSettings:
    return SignupSettings(enabled=await service.signup_enabled(session, user))


@router.put("/customers/signup-form", response_model=SignupSettings)
async def set_signup_form(data: SignupSettings, user: Edit, session: SessionDep) -> SignupSettings:
    return SignupSettings(enabled=await service.set_signup(session, user, data.enabled))


@router.get("/customers/qr")
async def qr_code(
    user: View, url: Annotated[str, Query(min_length=8, max_length=300, pattern=r"^https?://")]
) -> Response:
    """QR code (SVG) of the sign-up page address, to print for the counter."""
    # A full SVG file (with its namespace), so it works in an <img> tag.
    out = io.BytesIO()
    segno.make(url, error="m").save(out, kind="svg", scale=8, border=2, dark="#1d2144", xmldecl=False)
    return Response(content=out.getvalue(), media_type="image/svg+xml")


@router.get("/customers/{customer_id}", response_model=CustomerOut)
async def get_customer(customer_id: uuid.UUID, user: View, session: SessionDep) -> CustomerOut:
    return await service.customer_out(session, await service.get_customer(session, user, customer_id))


@router.put("/customers/{customer_id}", response_model=CustomerOut)
async def update_customer(
    customer_id: uuid.UUID, data: CustomerIn, user: Edit, session: SessionDep
) -> CustomerOut:
    return await service.update_customer(session, user, customer_id, data)


@router.delete("/customers/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_customer(customer_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    await service.get_customer(session, user, customer_id)
    await service.delete_customers(session, user, [customer_id])
