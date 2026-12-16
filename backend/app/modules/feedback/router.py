"""What's new and the NPS survey: shop side and Admin → What's new / Feedback."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status

from app.modules.admin.deps import CurrentAdmin, SuperAdmin, SupportAdmin
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.feedback import service

router = APIRouter(tags=["feedback"])


def _admin_view(request: Request) -> bool:
    return getattr(request.state, "admin_view", None) is not None


@router.get("/whats-new", response_model=service.WhatsNew)
async def whats_new(user: CurrentUser, session: SessionDep) -> service.WhatsNew:
    return await service.whats_new(session, user)


@router.post("/whats-new/seen", status_code=status.HTTP_204_NO_CONTENT)
async def whats_new_seen(user: CurrentUser, session: SessionDep, request: Request) -> Response:
    if not _admin_view(request):  # an admin looking around doesn't clear the owner's dot
        await service.mark_seen(session, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/nps", response_model=service.NpsAsk)
async def nps_ask(user: CurrentUser, session: SessionDep, request: Request) -> service.NpsAsk:
    return service.NpsAsk(ask=await service.should_ask(session, user, _admin_view(request)))


@router.post("/nps", status_code=status.HTTP_204_NO_CONTENT)
async def nps_answer(
    data: service.NpsIn, user: CurrentUser, session: SessionDep, request: Request
) -> Response:
    await service.answer(session, user, data, _admin_view(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- admin ----


@router.get("/admin/changelog", response_model=list[service.EntryOut])
async def changelog(_: CurrentAdmin, session: SessionDep) -> list[service.EntryOut]:
    """Drafts first, then published notes, newest first."""
    return await service.admin_entries(session)


@router.post("/admin/changelog", response_model=service.EntryOut, status_code=status.HTTP_201_CREATED)
async def changelog_add(data: service.EntryIn, admin: SupportAdmin, session: SessionDep) -> service.EntryOut:
    return await service.create_entry(session, admin, data)


@router.put("/admin/changelog/{entry_id}", response_model=service.EntryOut)
async def changelog_edit(
    entry_id: uuid.UUID, data: service.EntryIn, admin: SupportAdmin, session: SessionDep
) -> service.EntryOut:
    return await service.update_entry(session, admin, entry_id, data)


@router.delete("/admin/changelog/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def changelog_delete(entry_id: uuid.UUID, admin: SupportAdmin, session: SessionDep) -> Response:
    await service.delete_entry(session, admin, entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/admin/nps", response_model=service.NpsPage)
async def nps(
    _: CurrentAdmin,
    session: SessionDep,
    days: Annotated[int, Query(ge=7, le=730)] = 90,
    group: service.Group = "all",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=1000)] = 25,
) -> service.NpsPage:
    """NPS for the period, the last 6 months, and the answers."""
    return await service.nps_page(session, days=days, group=group, page=page, page_size=page_size)


@router.put("/admin/nps/settings", response_model=service.NpsSettings)
async def nps_settings(
    data: service.NpsSettings, admin: SuperAdmin, session: SessionDep
) -> service.NpsSettings:
    return await service.save_nps_settings(session, admin, data)
