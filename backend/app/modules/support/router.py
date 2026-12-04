import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status

from app.modules.admin.deps import CurrentAdmin
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.support import service
from app.modules.support.schemas import (
    AdminMessageCreate,
    Assignee,
    MessageCreate,
    TicketCreate,
    TicketDetail,
    TicketPage,
    TicketRow,
    TicketUpdate,
)

router = APIRouter(tags=["support"])


@router.get("/support/tickets", response_model=list[TicketRow])
async def my_tickets(user: CurrentUser, session: SessionDep) -> list[TicketRow]:
    """Every ticket of this shop, latest activity first."""
    return await service.list_shop_tickets(session, user)


@router.post("/support/tickets", response_model=TicketDetail, status_code=status.HTTP_201_CREATED)
async def open_ticket(data: TicketCreate, user: CurrentUser, session: SessionDep) -> TicketDetail:
    ticket = await service.create_ticket(session, user, data)
    return await service.shop_ticket(session, user, ticket.id)


@router.get("/support/tickets/{ticket_id}", response_model=TicketDetail)
async def my_ticket(ticket_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> TicketDetail:
    return await service.shop_ticket(session, user, ticket_id)


@router.post("/support/tickets/{ticket_id}/messages", response_model=TicketDetail)
async def reply(
    ticket_id: uuid.UUID, data: MessageCreate, user: CurrentUser, session: SessionDep
) -> TicketDetail:
    """Replying to a closed ticket opens it again."""
    return await service.shop_reply(session, user, ticket_id, data)


@router.post("/support/tickets/{ticket_id}/close", response_model=TicketDetail)
async def close(ticket_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> TicketDetail:
    return await service.shop_close(session, user, ticket_id)


@router.get("/admin/tickets", response_model=TicketPage)
async def admin_tickets(
    admin: CurrentAdmin,
    session: SessionDep,
    status: Literal["open", "waiting", "closed"] | None = None,
    mine: bool = False,
    unassigned: bool = False,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> TicketPage:
    return await service.list_admin_tickets(
        session,
        admin,
        status=status,
        mine=mine,
        unassigned=unassigned,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/admin/tickets/assignees", response_model=list[Assignee])
async def ticket_assignees(_: CurrentAdmin, session: SessionDep) -> list[Assignee]:
    return await service.assignees(session)


@router.get("/admin/tickets/{ticket_id}", response_model=TicketDetail)
async def admin_ticket(ticket_id: uuid.UUID, _: CurrentAdmin, session: SessionDep) -> TicketDetail:
    """Includes internal notes."""
    return await service.admin_ticket(session, ticket_id)


@router.post("/admin/tickets/{ticket_id}/messages", response_model=TicketDetail)
async def admin_reply(
    ticket_id: uuid.UUID, data: AdminMessageCreate, admin: CurrentAdmin, session: SessionDep
) -> TicketDetail:
    """A reply sets the ticket to waiting and tells the shop; internal=true is a private note."""
    return await service.admin_reply(session, admin, ticket_id, data)


@router.patch("/admin/tickets/{ticket_id}", response_model=TicketDetail)
async def update_ticket(
    ticket_id: uuid.UUID, data: TicketUpdate, admin: CurrentAdmin, session: SessionDep
) -> TicketDetail:
    return await service.update_ticket(session, admin, ticket_id, data)
