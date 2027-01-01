import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.core.sorting import PageSizeParam
from app.modules.auth.deps import SessionDep
from app.modules.auth.models import User
from app.modules.purchasing import forecast as forecasts
from app.modules.purchasing import returns, service
from app.modules.purchasing.schemas import (
    CreditIn,
    CreditOut,
    CreditPage,
    Forecast,
    OrderEdit,
    OrderIn,
    OrderOut,
    OrderPage,
    OrderReceive,
    OrderStatus,
    ReorderRequest,
    ReorderResult,
    ReturnCredit,
    ReturnEdit,
    ReturnIn,
    ReturnOut,
    ReturnPage,
    ReturnStatus,
    Suggestion,
    SupplierEdit,
    SupplierIn,
    SupplierOut,
)
from app.modules.team.permissions import allowed

router = APIRouter(tags=["purchasing"])

View = Annotated[User, allowed("purchases.view")]
Order = Annotated[User, allowed("purchases.order")]
Receive = Annotated[User, allowed("purchases.receive")]
Suppliers = Annotated[User, allowed("purchases.suppliers")]
Page = Annotated[int, Query(ge=1, le=100_000)]


@router.get("/suppliers", response_model=list[SupplierOut])
async def suppliers(user: View, session: SessionDep, include_inactive: bool = False) -> list[SupplierOut]:
    return await service.suppliers(session, user, include_inactive=include_inactive)


@router.post("/suppliers", response_model=SupplierOut, status_code=201)
async def add_supplier(data: SupplierIn, user: Suppliers, session: SessionDep) -> SupplierOut:
    return await service.add_supplier(session, user, data)


@router.patch("/suppliers/{supplier_id}", response_model=SupplierOut)
async def edit_supplier(
    supplier_id: uuid.UUID, data: SupplierEdit, user: Suppliers, session: SessionDep
) -> SupplierOut:
    return await service.edit_supplier(session, user, supplier_id, data)


@router.get("/purchase-orders", response_model=OrderPage)
async def orders(
    user: View,
    session: SessionDep,
    supplier_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    status: OrderStatus | Literal["open"] | None = None,
    page: Page = 1,
    page_size: PageSizeParam = 50,
) -> OrderPage:
    return await service.orders(
        session,
        user,
        supplier_id=supplier_id,
        branch_id=branch_id,
        status=status,
        page=page,
        page_size=page_size,
    )


@router.get("/purchase-orders/suggest", response_model=list[Suggestion])
async def suggest(
    branch_id: uuid.UUID,
    user: View,
    session: SessionDep,
    supplier_id: uuid.UUID | None = None,
    out_of_stock: bool = False,
) -> list[Suggestion]:
    """Low-stock items at a location and how many to order (1,000 at most). With out_of_stock=true also those
    that ran out but have no low stock alert, one of each; their reorder_point is null."""
    return await service.suggest(session, user, branch_id, supplier_id, out_of_stock)


@router.get("/purchase-orders/forecast", response_model=list[Forecast])
async def forecast(
    branch_id: uuid.UUID,
    user: View,
    session: SessionDep,
    supplier_id: uuid.UUID | None = None,
    days: Annotated[int, Query(ge=7, le=365, description="Look at the sales of this many days")] = 30,
    cover: Annotated[int, Query(ge=1, le=180, description="Have enough for this many days")] = 14,
) -> list[Forecast]:
    """What to order at a location, from how fast it sells there; low items too. Soonest to run out first."""
    return await forecasts.forecast(session, user, branch_id, days=days, cover=cover, supplier_id=supplier_id)


@router.post("/purchase-orders/reorder", response_model=ReorderResult, status_code=201)
async def reorder(data: ReorderRequest, user: Order, session: SessionDep) -> ReorderResult:
    """Draft purchase orders, one per supplier, for everything low at a location."""
    return await service.reorder(session, user, data)


@router.post("/purchase-orders", response_model=OrderOut, status_code=201)
async def create_order(data: OrderIn, user: Order, session: SessionDep) -> OrderOut:
    """A draft: stock changes when it is received. For a line bought by the carton send `pack` with the
    carton's cost, and `quantity` in single units (3 cartons of 10 = 30)."""
    return await service.create_order(session, user, data)


@router.get("/purchase-orders/{order_id}", response_model=OrderOut)
async def get_order(order_id: uuid.UUID, user: View, session: SessionDep) -> OrderOut:
    return await service.get_order(session, user, order_id)


@router.patch("/purchase-orders/{order_id}", response_model=OrderOut)
async def edit_order(order_id: uuid.UUID, data: OrderEdit, user: Order, session: SessionDep) -> OrderOut:
    return await service.edit_order(session, user, order_id, data)


@router.post("/purchase-orders/{order_id}/order", response_model=OrderOut)
async def mark_ordered(order_id: uuid.UUID, user: Order, session: SessionDep) -> OrderOut:
    return await service.mark_ordered(session, user, order_id)


@router.post("/purchase-orders/{order_id}/receive", response_model=OrderOut)
async def receive(order_id: uuid.UUID, data: OrderReceive, user: Receive, session: SessionDep) -> OrderOut:
    """Add what arrived to stock at the delivery location. Quantities are in single units, also on a line
    bought by the carton; a different invoice price then goes in `pack_cost`."""
    return await service.receive(session, user, order_id, data)


@router.post("/purchase-orders/{order_id}/close", response_model=OrderOut)
async def close(order_id: uuid.UUID, user: Order, session: SessionDep) -> OrderOut:
    return await service.close(session, user, order_id)


@router.post("/purchase-orders/{order_id}/cancel", response_model=OrderOut)
async def cancel(order_id: uuid.UUID, user: Order, session: SessionDep) -> OrderOut:
    return await service.cancel(session, user, order_id)


# ---------- back to the supplier, and their credit ----------


@router.get("/supplier-returns", response_model=ReturnPage)
async def supplier_returns(
    user: View,
    session: SessionDep,
    supplier_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    order_id: uuid.UUID | None = None,
    status: ReturnStatus | None = None,
    page: Page = 1,
    page_size: PageSizeParam = 50,
) -> ReturnPage:
    """Newest first, without their lines. `status=sent` = the supplier still has to give credit."""
    return await returns.listing(
        session,
        user,
        supplier_id=supplier_id,
        branch_id=branch_id,
        order_id=order_id,
        status=status,
        page=page,
        page_size=page_size,
    )


@router.post("/supplier-returns", response_model=ReturnOut, status_code=201)
async def create_return(data: ReturnIn, user: Order, session: SessionDep) -> ReturnOut:
    """A draft, or with `send` the stock leaves at once (that needs purchases.receive too). With `order_id`
    the supplier, the location and the prices come from that purchase order."""
    return await returns.create(session, user, data)


@router.get("/supplier-returns/{return_id}", response_model=ReturnOut)
async def get_return(return_id: uuid.UUID, user: View, session: SessionDep) -> ReturnOut:
    return await returns.get(session, user, return_id)


@router.patch("/supplier-returns/{return_id}", response_model=ReturnOut)
async def edit_return(return_id: uuid.UUID, data: ReturnEdit, user: Order, session: SessionDep) -> ReturnOut:
    """`lines` replaces all lines, and only on a draft. Reference and note can change until it is cancelled."""
    return await returns.edit(session, user, return_id, data)


@router.post("/supplier-returns/{return_id}/send", response_model=ReturnOut)
async def send_return(return_id: uuid.UUID, user: Receive, session: SessionDep) -> ReturnOut:
    """Takes the stock off the location; there must be enough. The batch that expires first goes first."""
    return await returns.send(session, user, return_id)


@router.post("/supplier-returns/{return_id}/credit", response_model=ReturnOut)
async def credit_return(
    return_id: uuid.UUID, data: ReturnCredit, user: Order, session: SessionDep
) -> ReturnOut:
    """Once per return, after it was sent. The amount goes to the supplier's credit, to use later. Given by
    mistake: delete the entry (`DELETE /supplier-credits/{credit_id}`) and the return is waiting again."""
    return await returns.give_credit(session, user, return_id, data)


@router.post("/supplier-returns/{return_id}/cancel", response_model=ReturnOut)
async def cancel_return(return_id: uuid.UUID, user: Receive, session: SessionDep) -> ReturnOut:
    """A draft, or one the supplier didn't take: then the stock goes back on the shelf, in its batches."""
    return await returns.cancel(session, user, return_id)


@router.get("/suppliers/{supplier_id}/credits", response_model=CreditPage)
async def supplier_credits(
    supplier_id: uuid.UUID, user: View, session: SessionDep, page: Page = 1, page_size: PageSizeParam = 50
) -> CreditPage:
    return await returns.credits(session, user, supplier_id, page=page, page_size=page_size)


@router.post("/suppliers/{supplier_id}/credits", response_model=CreditOut, status_code=201)
async def add_credit(supplier_id: uuid.UUID, data: CreditIn, user: Order, session: SessionDep) -> CreditOut:
    """`amount` is always above zero; `kind` says if the credit grows or shrinks. No more can be used or
    paid out than the supplier owes, nor used on an order than it costs."""
    return await returns.add_credit(session, user, supplier_id, data)


@router.delete("/supplier-credits/{credit_id}")
async def delete_credit(credit_id: uuid.UUID, user: Order, session: SessionDep) -> None:
    """Not when the credit was already used. Deleting the credit of a return sets the return back to sent."""
    await returns.delete_credit(session, user, credit_id)
