from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from app.modules.admin.deps import CurrentAdmin, SuperAdmin, SupportAdmin
from app.modules.auth.deps import SessionDep
from app.modules.monitoring import alerts, service
from app.modules.monitoring.schemas import ErrorDetail, ErrorGroup, Monitoring

router = APIRouter(prefix="/admin/monitoring", tags=["saas admin"])
public_router = APIRouter(tags=["status"])

Fingerprint = Annotated[str, Path(pattern=r"^[0-9a-f]{16}$")]


@router.get("", response_model=Monitoring)
async def overview(_: CurrentAdmin, session: SessionDep) -> Monitoring:
    """Health checks, last hour of API traffic, background jobs, shop activity, error counts."""
    return await service.overview(session)


@router.get("/errors", response_model=list[ErrorGroup])
async def errors(
    _: SupportAdmin,
    session: SessionDep,
    days: Annotated[int, Query(ge=1, le=30)] = 7,
    include_fixed: bool = False,
) -> list[ErrorGroup]:
    """Server errors grouped by cause, newest first."""
    return await service.error_groups(session, days, include_fixed)


@router.get("/errors/{fingerprint}", response_model=ErrorDetail)
async def error_detail(fingerprint: Fingerprint, _: SupportAdmin, session: SessionDep) -> ErrorDetail:
    return await service.error_detail(session, fingerprint)


@router.post("/errors/{fingerprint}/fixed", status_code=status.HTTP_204_NO_CONTENT)
async def mark_fixed(fingerprint: Fingerprint, admin: SupportAdmin, session: SessionDep) -> None:
    """Hide this error until it happens again."""
    await service.mark_fixed(session, admin, fingerprint)


@router.get("/alerts", response_model=alerts.AlertsPage)
async def alert_list(_: CurrentAdmin, session: SessionDep) -> alerts.AlertsPage:
    """Open alerts, the last 50 resolved, each part's status now, and who gets the emails."""
    return await alerts.alerts_page(session)


@router.put("/alerts/settings", response_model=alerts.AlertSettings)
async def alert_settings(
    data: alerts.AlertSettings, admin: SuperAdmin, session: SessionDep
) -> alerts.AlertSettings:
    return await alerts.save_alert_settings(session, admin, data)


@router.post("/alerts/test", response_model=list[str])
async def alert_test(admin: SuperAdmin, session: SessionDep) -> list[str]:
    """In-app notification plus an email to everyone who gets alerts. Returns the addresses."""
    return await alerts.send_test(session, admin)


@public_router.get("/status", response_model=alerts.PublicStatus)
async def public_status(session: SessionDep, response: Response) -> alerts.PublicStatus:
    """Public: each part of OpalPOS now and over 90 days. 503 during an outage (for uptime monitors)."""
    result = await alerts.public_status(session)
    if result.overall == "outage":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    response.headers["Cache-Control"] = "no-store"
    return result
