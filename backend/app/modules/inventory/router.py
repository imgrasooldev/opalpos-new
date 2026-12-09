import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.modules.auth.deps import SessionDep
from app.modules.auth.models import User
from app.modules.inventory import service
from app.modules.inventory.schemas import (
    AdjustIn,
    AdjustResult,
    HistoryPage,
    HistoryReason,
    StockPage,
    StockSummary,
)
from app.modules.team.permissions import allowed, can

router = APIRouter(prefix="/inventory", tags=["inventory"])

ViewStock = Annotated[User, allowed("inventory.view")]
AdjustStock = Annotated[User, allowed("inventory.edit")]
Page = Annotated[int, Query(ge=1, le=100_000)]
PageSize = Annotated[int, Query(ge=1, le=200)]


@router.get("", response_model=StockPage)
async def stock(
    user: ViewStock,
    session: SessionDep,
    branch_id: uuid.UUID | None = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    category_id: uuid.UUID | None = None,
    status: service.StockFilter = "all",
    page: Page = 1,
    page_size: PageSize = 50,
) -> StockPage:
    """Stock on hand per variant (tracked, active items). Costs only for people with products.edit."""
    show_cost = await can(session, user, "products.edit")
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
    show_cost = await can(session, user, "products.edit")
    return await service.summary(session, user, branch_id=branch_id, show_cost=show_cost)


@router.post("/adjust", response_model=AdjustResult)
async def adjust(data: AdjustIn, user: AdjustStock, session: SessionDep) -> AdjustResult:
    """Needs inventory.edit. Received, returned, recount (set the count), damaged, theft, lost."""
    return await service.adjust(session, user, data)


@router.get("/history", response_model=HistoryPage)
async def history(
    user: ViewStock,
    session: SessionDep,
    branch_id: uuid.UUID | None = None,
    variant_id: uuid.UUID | None = None,
    reason: HistoryReason | None = None,
    page: Page = 1,
    page_size: PageSize = 50,
) -> HistoryPage:
    return await service.history(
        session,
        user,
        branch_id=branch_id,
        variant_id=variant_id,
        reason=reason,
        page=page,
        page_size=page_size,
    )
