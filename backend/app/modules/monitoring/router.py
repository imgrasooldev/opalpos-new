from typing import Annotated

from fastapi import APIRouter, Path, Query, status

from app.modules.admin.deps import CurrentAdmin, SupportAdmin
from app.modules.auth.deps import SessionDep
from app.modules.monitoring import service
from app.modules.monitoring.schemas import ErrorDetail, ErrorGroup, Monitoring

router = APIRouter(prefix="/admin/monitoring", tags=["saas admin"])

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
