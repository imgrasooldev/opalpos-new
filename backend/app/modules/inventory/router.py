import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.errors import AppError
from app.core.sorting import PageSizeParam
from app.modules.auth.deps import SessionDep
from app.modules.auth.models import User
from app.modules.inventory import alerts, counts, expiry, service, slow, transfers
from app.modules.inventory.schemas import (
    AdjustIn,
    AdjustResult,
    AlertSettings,
    CountFinish,
    CountIn,
    CountOut,
    CountPage,
    CountSave,
    CountScan,
    CountScanned,
    CountStatus,
    ExpiryPage,
    ExpiryStatus,
    HistoryPage,
    HistoryReason,
    LotEdit,
    ReorderIn,
    SlowPage,
    StockAlerts,
    StockPage,
    StockSummary,
    TransferEdit,
    TransferIn,
    TransferOut,
    TransferPage,
    TransferReceive,
    TransferStatus,
    WriteOff,
)
from app.modules.team.permissions import allowed, can

router = APIRouter(prefix="/inventory", tags=["inventory"])

ViewStock = Annotated[User, allowed("inventory.view")]
AdjustStock = Annotated[User, allowed("inventory.adjust")]
MoveStock = Annotated[User, allowed("inventory.transfer")]
CountStock = Annotated[User, allowed("inventory.count")]
WriteOffStock = Annotated[User, allowed("inventory.expiry")]
SetLevels = Annotated[User, allowed("inventory.levels")]


async def see_costs(session: SessionDep, user: User) -> bool:
    """Costs and value at cost: people who edit items, or who were given inventory.costs."""
    return await can(session, user, "products.edit") or await can(session, user, "inventory.costs")


Page = Annotated[int, Query(ge=1, le=100_000)]


@router.get("", response_model=StockPage)
async def stock(
    user: ViewStock,
    session: SessionDep,
    branch_id: uuid.UUID | None = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    category_id: uuid.UUID | None = None,
    status: service.StockFilter = "all",
    page: Page = 1,
    page_size: PageSizeParam = 50,
) -> StockPage:
    """Stock on hand per variant (tracked, active items). Costs only for people with products.edit."""
    show_cost = await see_costs(session, user)
    return await service.stock(
        session,
        user,
        branch_id=branch_id,
        search=search,
        category_id=category_id,
        status=status,
        show_cost=show_cost,
        page=page,
        page_size=page_size,
    )


@router.get("/summary", response_model=StockSummary)
async def summary(user: ViewStock, session: SessionDep, branch_id: uuid.UUID | None = None) -> StockSummary:
    show_cost = await see_costs(session, user)
    return await service.summary(session, user, branch_id=branch_id, show_cost=show_cost)


@router.get("/slow", response_model=SlowPage)
async def slow_stock(
    user: ViewStock,
    session: SessionDep,
    days: Annotated[int, Query(ge=7, le=730)] = 60,
    branch_id: uuid.UUID | None = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    category_id: uuid.UUID | None = None,
    sort: slow.SlowSort = "value",
    page: Page = 1,
    page_size: PageSizeParam = 50,
) -> SlowPage:
    """Items on the shelf that didn't sell for `days` days, with the money stuck in them.

    New stock gets its time first: an item that came in, or came back after being out, less than `days`
    ago is not listed. A sale that was returned in full doesn't count as sold. `sort`: `value` = most
    money first, `idle` = longest without a sale first. With `branch_id`, sales and stock of that
    location only. Costs only for people with products.edit or inventory.costs.
    """
    return await slow.slow_stock(
        session,
        user,
        days=days,
        branch_id=branch_id,
        search=search,
        category_id=category_id,
        sort=sort,
        show_cost=await see_costs(session, user),
        page=page,
        page_size=page_size,
    )


@router.post("/adjust", response_model=AdjustResult)
async def adjust(data: AdjustIn, user: AdjustStock, session: SessionDep) -> AdjustResult:
    """Needs inventory.adjust. Initial, received, returned, recount (set the count), damaged, theft, lost."""
    if any(line.unit_cost is not None for line in data.lines) and not await can(
        session, user, "products.edit"
    ):
        raise AppError(403, "forbidden", "You can't change purchase prices.")
    return await service.adjust(session, user, data)


@router.put("/reorder", response_model=AdjustResult)
async def reorder(data: ReorderIn, user: SetLevels, session: SessionDep) -> AdjustResult:
    """A location's own reorder point, order-up-to level and shelf spot per item."""
    return await service.set_reorder(session, user, data)


@router.get("/history", response_model=HistoryPage)
async def history(
    user: ViewStock,
    session: SessionDep,
    branch_id: uuid.UUID | None = None,
    variant_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    reason: HistoryReason | None = None,
    page: Page = 1,
    page_size: PageSizeParam = 50,
) -> HistoryPage:
    return await service.history(
        session,
        user,
        branch_id=branch_id,
        variant_id=variant_id,
        product_id=product_id,
        reason=reason,
        page=page,
        page_size=page_size,
    )


# ---------- transfers between locations ----------


@router.get("/transfers", response_model=TransferPage)
async def transfer_list(
    user: ViewStock,
    session: SessionDep,
    branch_id: uuid.UUID | None = None,
    status: TransferStatus | None = None,
    page: Page = 1,
    page_size: PageSizeParam = 50,
) -> TransferPage:
    return await transfers.listing(
        session, user, branch_id=branch_id, status=status, page=page, page_size=page_size
    )


@router.post("/transfers", response_model=TransferOut, status_code=201)
async def transfer_create(data: TransferIn, user: MoveStock, session: SessionDep) -> TransferOut:
    """A draft (or, with send, sent at once). Needs inventory.transfer and access to one of the two locations."""
    return await transfers.create(session, user, data)


@router.get("/transfers/{transfer_id}", response_model=TransferOut)
async def transfer_get(transfer_id: uuid.UUID, user: ViewStock, session: SessionDep) -> TransferOut:
    return await transfers.get(session, user, transfer_id)


@router.patch("/transfers/{transfer_id}", response_model=TransferOut)
async def transfer_edit(
    transfer_id: uuid.UUID, data: TransferEdit, user: MoveStock, session: SessionDep
) -> TransferOut:
    return await transfers.edit(session, user, transfer_id, data)


@router.post("/transfers/{transfer_id}/send", response_model=TransferOut)
async def transfer_send(transfer_id: uuid.UUID, user: MoveStock, session: SessionDep) -> TransferOut:
    """Stock leaves the sending location now. Needs access to the sending location."""
    return await transfers.send(session, user, transfer_id)


@router.post("/transfers/{transfer_id}/receive", response_model=TransferOut)
async def transfer_receive(
    transfer_id: uuid.UUID, data: TransferReceive, user: MoveStock, session: SessionDep
) -> TransferOut:
    """Add what arrived (everything sent, or the counts given). Needs access to the receiving location."""
    return await transfers.receive(session, user, transfer_id, data)


@router.post("/transfers/{transfer_id}/cancel", response_model=TransferOut)
async def transfer_cancel(transfer_id: uuid.UUID, user: MoveStock, session: SessionDep) -> TransferOut:
    """A draft, or one on its way (its stock goes back to the sender)."""
    return await transfers.cancel(session, user, transfer_id)


# ---------- stock counts ----------


@router.get("/counts", response_model=CountPage)
async def count_list(
    user: ViewStock,
    session: SessionDep,
    branch_id: uuid.UUID | None = None,
    status: CountStatus | None = None,
    page: Page = 1,
    page_size: PageSizeParam = 50,
) -> CountPage:
    show_cost = await see_costs(session, user)
    return await counts.listing(
        session, user, branch_id=branch_id, status=status, show_cost=show_cost, page=page, page_size=page_size
    )


@router.post("/counts", response_model=CountOut, status_code=201)
async def count_create(data: CountIn, user: CountStock, session: SessionDep) -> CountOut:
    show_cost = await see_costs(session, user)
    return await counts.create(session, user, data, show_cost=show_cost)


@router.get("/counts/{count_id}", response_model=CountOut)
async def count_get(count_id: uuid.UUID, user: ViewStock, session: SessionDep) -> CountOut:
    show_cost = await see_costs(session, user)
    return await counts.get(session, user, count_id, show_cost=show_cost)


@router.put("/counts/{count_id}/lines", response_model=CountOut)
async def count_save(count_id: uuid.UUID, data: CountSave, user: CountStock, session: SessionDep) -> CountOut:
    show_cost = await see_costs(session, user)
    return await counts.save(session, user, count_id, data, show_cost=show_cost)


@router.post("/counts/{count_id}/scan", response_model=CountScanned)
async def count_scan(
    count_id: uuid.UUID, data: CountScan, user: CountStock, session: SessionDep
) -> CountScanned:
    """Count one item with a phone: a barcode adds 1 (a carton what it holds). Several people can scan
    into one count at the same time. 404 `unknown_barcode`: send it again with `variant_id` to save it
    on that item (needs `products.edit`)."""
    return await counts.scan(session, user, count_id, data)


@router.post("/counts/{count_id}/finish", response_model=CountOut)
async def count_finish(
    count_id: uuid.UUID, data: CountFinish, user: CountStock, session: SessionDep
) -> CountOut:
    """Apply the counts: each counted item is set to its count."""
    show_cost = await see_costs(session, user)
    return await counts.finish(session, user, count_id, data, show_cost=show_cost)


@router.post("/counts/{count_id}/cancel", response_model=CountOut)
async def count_cancel(count_id: uuid.UUID, user: CountStock, session: SessionDep) -> CountOut:
    show_cost = await see_costs(session, user)
    return await counts.cancel(session, user, count_id, show_cost=show_cost)


# ---------- expiry and alerts ----------


@router.get("/alerts", response_model=StockAlerts)
async def stock_alerts(user: ViewStock, session: SessionDep) -> StockAlerts:
    """Out of stock, low, expiring soon and expired, at your locations (for the dashboard)."""
    return await alerts.for_dashboard(session, user)


@router.get("/alert-settings", response_model=AlertSettings)
async def alert_settings(user: ViewStock, session: SessionDep) -> AlertSettings:
    return await expiry.settings(session, user)


@router.put("/alert-settings", response_model=AlertSettings)
async def save_alert_settings(data: AlertSettings, user: SetLevels, session: SessionDep) -> AlertSettings:
    return await expiry.save_settings(session, user, data)


@router.get("/expiry", response_model=ExpiryPage)
async def expiring(
    user: ViewStock,
    session: SessionDep,
    branch_id: uuid.UUID | None = None,
    status: ExpiryStatus = "soon",
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Page = 1,
    page_size: PageSizeParam = 50,
) -> ExpiryPage:
    """Batches with an expiry date, soonest first. soon = within the shop's warning days."""
    show_cost = await see_costs(session, user)
    return await expiry.lots(
        session,
        user,
        branch_id=branch_id,
        status=status,
        search=search,
        show_cost=show_cost,
        page=page,
        page_size=page_size,
    )


@router.patch("/lots/{lot_id}")
async def edit_lot(lot_id: uuid.UUID, data: LotEdit, user: WriteOffStock, session: SessionDep) -> None:
    await expiry.edit_lot(session, user, lot_id, data)


@router.post("/lots/{lot_id}/write-off")
async def write_off(lot_id: uuid.UUID, data: WriteOff, user: WriteOffStock, session: SessionDep) -> None:
    """Take what is left of the batch off stock (reason: expired)."""
    await expiry.write_off(session, user, lot_id, data.note)
