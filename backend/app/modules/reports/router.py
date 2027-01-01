import uuid

from fastapi import APIRouter

from app.core.periods import FromParam, ToParam
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.reports import losses, service
from app.modules.reports.schemas import LossReport, SalesReport

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/sales", response_model=SalesReport)
async def sales_report(
    user: CurrentUser,
    session: SessionDep,
    start: FromParam = None,
    end: ToParam = None,
    branch_id: uuid.UUID | None = None,
) -> SalesReport:
    """Sales, returns, payments, taxes, items, categories, staff and locations from one day to another."""
    return await service.sales_report(session, user, start, end, branch_id)


@router.get("/losses", response_model=LossReport)
async def loss_report(
    user: CurrentUser,
    session: SessionDep,
    start: FromParam = None,
    end: ToParam = None,
    branch_id: uuid.UUID | None = None,
) -> LossReport:
    """Stock written off as damaged, stolen, lost or expired: how much, what it cost, where and by whom.

    Needs reports.view; costs only for people with products.edit or inventory.costs. Differences found by
    counting are in `counts`, not in the losses. What a customer brought back and was thrown away is a
    return: see the sales report.
    """
    return await losses.loss_report(session, user, start, end, branch_id)
