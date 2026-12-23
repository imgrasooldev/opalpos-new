import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query, status

from app.core.sorting import PageSizeParam
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.catalog.schemas import VariantHit
from app.modules.sales import held, service
from app.modules.sales.schemas import (
    CartIn,
    CheckoutIn,
    EmailReceipt,
    HeldSaleOut,
    HoldIn,
    Quote,
    ReturnIn,
    SaleOut,
    SalePage,
)

router = APIRouter(tags=["sales"])

DeviceToken = Annotated[str | None, Header(alias="X-Register-Token")]


@router.post("/register/quote", response_model=Quote)
async def quote(data: CartIn, user: CurrentUser, session: SessionDep, token: DeviceToken = None) -> Quote:
    """Prices, discounts, tax and the total for a cart on this register (nothing is saved)."""
    return await service.quote(session, user, token, data)


@router.post("/register/sales", response_model=SaleOut, status_code=status.HTTP_201_CREATED)
async def checkout(
    data: CheckoutIn, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> SaleOut:
    """Needs sales.sell. Discounts need sales.discount or a manager's PIN; cash needs an open drawer."""
    return await service.checkout(session, user, token, data)


@router.get("/register/quick-items", response_model=list[VariantHit])
async def quick_items(user: CurrentUser, session: SessionDep, token: DeviceToken = None) -> list[VariantHit]:
    """One-tap items for the Sell screen: best sellers at this register's location first."""
    return await service.quick_items(session, user, token)


@router.get("/register/held", response_model=list[HeldSaleOut])
async def list_held(user: CurrentUser, session: SessionDep, token: DeviceToken = None) -> list[HeldSaleOut]:
    """Sales on hold at this register's location, newest first."""
    return await held.list_held(session, user, token)


@router.post("/register/held", response_model=HeldSaleOut, status_code=status.HTTP_201_CREATED)
async def hold(
    data: HoldIn, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> HeldSaleOut:
    """Put the cart on hold (nothing is charged; stock isn't held)."""
    return await held.hold(session, user, token, data)


@router.post("/register/held/{held_id}/resume", response_model=HeldSaleOut)
async def resume(
    held_id: uuid.UUID, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> HeldSaleOut:
    """Load a held sale back on this register; it comes off the list."""
    return await held.resume(session, user, token, held_id)


@router.delete("/register/held/{held_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_held(
    held_id: uuid.UUID, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> None:
    await held.delete(session, user, token, held_id)


@router.post("/register/sales/{sale_id}/return", response_model=SaleOut, status_code=status.HTTP_201_CREATED)
async def return_sale(
    sale_id: uuid.UUID, data: ReturnIn, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> SaleOut:
    """Needs sales.refund or a manager's PIN. Restocked items go back on the shelf at this location."""
    return await service.return_sale(session, user, token, sale_id, data)


@router.get("/sales", response_model=SalePage)
async def list_sales(
    user: CurrentUser,
    session: SessionDep,
    branch_id: uuid.UUID | None = None,
    kind: Literal["sale", "return"] | None = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    start: date | None = None,
    end: date | None = None,
    customer_id: uuid.UUID | None = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: PageSizeParam = 25,
) -> SalePage:
    """Everyone's sales with sales.view; otherwise your own."""
    return await service.list_sales(
        session,
        user,
        branch_id=branch_id,
        kind=kind,
        search=search,
        start=start,
        end=end,
        customer_id=customer_id,
        page=page,
        page_size=page_size,
    )


@router.get("/sales/{sale_id}", response_model=SaleOut)
async def get_sale(sale_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> SaleOut:
    return await service.get_sale(session, user, sale_id)


@router.post("/sales/{sale_id}/email", status_code=status.HTTP_204_NO_CONTENT)
async def email_receipt(
    sale_id: uuid.UUID, data: EmailReceipt, user: CurrentUser, session: SessionDep
) -> None:
    await service.email_receipt(session, user, sale_id, data.email)
