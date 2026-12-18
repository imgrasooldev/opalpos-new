import uuid

from fastapi import APIRouter

from app.core.periods import FromParam, ToParam
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.reports import service
from app.modules.reports.schemas import SalesReport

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
