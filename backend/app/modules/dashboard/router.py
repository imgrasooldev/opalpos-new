from fastapi import APIRouter

from app.core.dashboard_layout import DashboardLayout
from app.core.periods import FromParam, ToParam
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.dashboard import service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=service.ShopDashboard)
async def dashboard(
    user: CurrentUser, session: SessionDep, start: FromParam = None, end: ToParam = None
) -> service.ShopDashboard:
    """Trends from one day to another in the shop's time zone; each part only if the person may see it."""
    return await service.shop_dashboard(session, user, start, end)


@router.get("/layout", response_model=DashboardLayout)
async def layout(user: CurrentUser) -> DashboardLayout:
    return DashboardLayout.model_validate({"widgets": user.dashboard_layout})


@router.put("/layout", response_model=DashboardLayout)
async def save_layout(data: DashboardLayout, user: CurrentUser, session: SessionDep) -> DashboardLayout:
    """Your own card order, sizes and hidden cards. Send widgets: null to go back to the default."""
    user.dashboard_layout = None if data.widgets is None else [w.model_dump() for w in data.widgets]
    await session.commit()
    return data
