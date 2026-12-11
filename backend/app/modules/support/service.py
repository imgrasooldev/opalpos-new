"""Support tickets: shops ask, the OpalPOS team answers. Each side is told about the other's replies."""

import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.sorting import apply_sort, page_of, search_filter
from app.modules.admin.models import AdminRole, PlatformAdmin
from app.modules.auth.models import User
from app.modules.business.models import Business
from app.modules.notifications.service import (
    Outbox,
    notify_admin_ids,
    notify_admins,
    notify_owners,
    notify_users,
)
from app.modules.support.models import CannedReply, Ticket, TicketMessage, TicketStatus
from app.modules.support.schemas import (
    AdminMessageCreate,
    Assignee,
    CannedReplyIn,
    CannedReplyOut,
    MessageCreate,
    MessageOut,
    TicketCreate,
    TicketDetail,
    TicketPage,
    TicketRow,
    TicketUpdate,
)

FIRST_NUMBER = 1001
NOT_FOUND = AppError(404, "not_found", "Ticket not found.")
SUPPORT_ROLES = [AdminRole.SuperAdmin, AdminRole.Support]
# How long a shop may wait for the team's answer (an open ticket), by priority.
SLA_HOURS = {"urgent": 2, "high": 8, "normal": 24, "low": 48}


def reply_due(ticket: Ticket) -> datetime | None:
    if ticket.status != TicketStatus.Open:
        return None
    since = _utc(ticket.last_message_at)
    assert since is not None
    return since + timedelta(hours=SLA_HOURS.get(ticket.priority, 24))


def _now() -> datetime:
    return datetime.now(UTC)


def _utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


# ----- shop side -----


async def create_ticket(session: AsyncSession, user: User, data: TicketCreate) -> Ticket:
    now = _now()
    for _attempt in range(3):
        number = (await session.scalar(select(func.max(Ticket.number))) or FIRST_NUMBER - 1) + 1
        ticket = Ticket(
            number=number,
            business_id=user.business_id,
            created_by_id=user.id,
            subject=data.subject.strip(),
            category=data.category,
            status=TicketStatus.Open,
            priority="normal",
            last_message_at=now,
        )
        try:
            async with session.begin_nested():
                session.add(ticket)
                await session.flush()
            break
        except IntegrityError:
            continue
    else:
        raise AppError(409, "try_again", "Please try again.")
    session.add(
        TicketMessage(
            ticket_id=ticket.id, author_type="shop", user_id=user.id, author_name=user.name, body=data.body
        )
    )
    business = await session.get(Business, user.business_id)
    await notify_admins(
        session,
        SUPPORT_ROLES,
        kind="ticket_new",
        title=f"New ticket #{ticket.number}: {ticket.subject}",
        body=f"From {business.name if business else 'a shop'} ({user.name}).",
        link=f"/admin/tickets/{ticket.id}",
    )
    await session.commit()
    return ticket


async def _shop_ticket(session: AsyncSession, user: User, ticket_id: uuid.UUID) -> Ticket:
    ticket = await session.get(Ticket, ticket_id)
    if ticket is None or ticket.business_id != user.business_id:
        raise NOT_FOUND
    return ticket


async def list_shop_tickets(session: AsyncSession, user: User) -> list[TicketRow]:
    tickets = list(
        await session.scalars(
            select(Ticket)
            .where(Ticket.business_id == user.business_id)
            .order_by(Ticket.last_message_at.desc())
        )
    )
    return await _rows(session, tickets, admin_view=False)


async def shop_ticket(session: AsyncSession, user: User, ticket_id: uuid.UUID) -> TicketDetail:
    return await _detail(session, await _shop_ticket(session, user, ticket_id), admin_view=False)


async def shop_reply(
    session: AsyncSession, user: User, ticket_id: uuid.UUID, data: MessageCreate
) -> TicketDetail:
    ticket = await _shop_ticket(session, user, ticket_id)
    session.add(
        TicketMessage(
            ticket_id=ticket.id, author_type="shop", user_id=user.id, author_name=user.name, body=data.body
        )
    )
    ticket.status = TicketStatus.Open  # also re-opens a closed ticket
    ticket.closed_at = None
    ticket.last_message_at = _now()
    title = f"Reply on #{ticket.number}: {ticket.subject}"
    body = f"{user.name}: {data.body[:180]}"
    link = f"/admin/tickets/{ticket.id}"
    if ticket.assigned_admin_id:
        await notify_admin_ids(
            session, [ticket.assigned_admin_id], kind="ticket_reply", title=title, body=body, link=link
        )
    else:
        await notify_admins(session, SUPPORT_ROLES, kind="ticket_reply", title=title, body=body, link=link)
    await session.commit()
    return await _detail(session, ticket, admin_view=False)


async def shop_close(session: AsyncSession, user: User, ticket_id: uuid.UUID) -> TicketDetail:
    ticket = await _shop_ticket(session, user, ticket_id)
    if ticket.status != TicketStatus.Closed:
        ticket.status = TicketStatus.Closed
        ticket.closed_at = _now()
        await session.commit()
    return await _detail(session, ticket, admin_view=False)


# ----- admin side -----


async def _admin_ticket(session: AsyncSession, ticket_id: uuid.UUID) -> Ticket:
    ticket = await session.get(Ticket, ticket_id)
    if ticket is None:
        raise NOT_FOUND
    return ticket


async def list_admin_tickets(
    session: AsyncSession,
    admin: PlatformAdmin,
    *,
    status: str | None,
    mine: bool,
    unassigned: bool,
    search: str | None,
    page: int,
    page_size: int,
    sort: str | None = None,
) -> TicketPage:
    filters: list[ColumnElement[bool]] = []
    if mine:
        filters.append(Ticket.assigned_admin_id == admin.id)
    if unassigned:
        filters.append(Ticket.assigned_admin_id.is_(None))
    if search:
        term = f"%{search.strip().lower()}%"
        shops = select(Business.id).where(func.lower(Business.name).like(term))
        conditions: list[ColumnElement[bool]] = [
            func.lower(Ticket.subject).like(term),
            Ticket.business_id.in_(shops),
        ]
        number = search.strip().lstrip("#")
        if re.fullmatch(r"[0-9]{1,9}", number):
            conditions.append(Ticket.number == int(number))
        filters.append(or_(*conditions))
    counts = dict(
        (
            await session.execute(
                select(Ticket.status, func.count(Ticket.id)).where(*filters).group_by(Ticket.status)
            )
        ).all()
    )
    now = _now()
    open_tickets = (
        await session.scalars(select(Ticket).where(*filters, Ticket.status == TicketStatus.Open))
    ).all()
    late = [t.id for t in open_tickets if (due := reply_due(t)) is not None and due < now]
    query = select(Ticket).where(*filters)
    if status == "overdue":
        query = query.where(Ticket.id.in_(late))
    elif status:
        query = query.where(Ticket.status == status)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    # Open tickets: longest wait first. Others: latest message first.
    order = Ticket.last_message_at.asc() if status in ("open", "overdue") else Ticket.last_message_at.desc()
    if sort:
        query = apply_sort(
            query,
            sort,
            {
                "subject": func.lower(Ticket.subject),
                "number": Ticket.number,
                "status": Ticket.status,
                "priority": case(
                    {"urgent": 4, "high": 3, "normal": 2, "low": 1}, value=Ticket.priority, else_=0
                ),
                "updated": Ticket.last_message_at,
                "created": Ticket.created_at,
            },
            "-updated",
            Ticket.id,
        )
    else:
        query = query.order_by(order)
    tickets = list(await session.scalars(query.offset((page - 1) * page_size).limit(page_size)))
    return TicketPage(
        items=await _rows(session, tickets, admin_view=True),
        total=total,
        page=page,
        page_size=page_size,
        counts={**{s.value: counts.get(s.value, 0) for s in TicketStatus}, "overdue": len(late)},
    )


async def admin_ticket(session: AsyncSession, ticket_id: uuid.UUID) -> TicketDetail:
    return await _detail(session, await _admin_ticket(session, ticket_id), admin_view=True)


async def _tell_shop(session: AsyncSession, ticket: Ticket, *, title: str, body: str, email: bool) -> None:
    outbox = Outbox()
    creator = await session.get(User, ticket.created_by_id) if ticket.created_by_id else None
    link = f"/support/{ticket.id}"
    if creator is not None and creator.is_active:
        await notify_users(
            session,
            [creator],
            kind="ticket_reply",
            title=title,
            body=body,
            link=link,
            email=email,
            outbox=outbox,
        )
    else:
        await notify_owners(
            session,
            ticket.business_id,
            kind="ticket_reply",
            title=title,
            body=body,
            link=link,
            email=email,
            outbox=outbox,
        )
    session.info.setdefault("outboxes", []).append(outbox)


async def _commit_and_send(session: AsyncSession) -> None:
    outboxes: list[Outbox] = session.info.pop("outboxes", [])
    await session.commit()
    for outbox in outboxes:
        await outbox.send()


async def admin_reply(
    session: AsyncSession, admin: PlatformAdmin, ticket_id: uuid.UUID, data: AdminMessageCreate
) -> TicketDetail:
    ticket = await _admin_ticket(session, ticket_id)
    session.add(
        TicketMessage(
            ticket_id=ticket.id,
            author_type="admin",
            admin_id=admin.id,
            author_name=admin.name,
            body=data.body,
            internal=data.internal,
        )
    )
    if not data.internal:
        ticket.status = TicketStatus.Waiting
        ticket.closed_at = None
        ticket.last_message_at = _now()
        if ticket.assigned_admin_id is None:
            ticket.assigned_admin_id = admin.id
        await _tell_shop(
            session,
            ticket,
            title=f"OpalPOS support replied to #{ticket.number}",
            body=data.body[:300],
            email=True,
        )
    await _commit_and_send(session)
    return await _detail(session, ticket, admin_view=True)


async def update_ticket(
    session: AsyncSession, admin: PlatformAdmin, ticket_id: uuid.UUID, data: TicketUpdate
) -> TicketDetail:
    ticket = await _admin_ticket(session, ticket_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("priority"):
        ticket.priority = changes["priority"]
    if "assigned_admin_id" in changes and changes["assigned_admin_id"] != ticket.assigned_admin_id:
        new_id = changes["assigned_admin_id"]
        if new_id is not None:
            assignee = await session.get(PlatformAdmin, new_id)
            if assignee is None or not assignee.is_active:
                raise AppError(404, "not_found", "Admin not found.")
            if assignee.id != admin.id:
                await notify_admin_ids(
                    session,
                    [assignee.id],
                    kind="ticket_assigned",
                    title=f"Ticket #{ticket.number} assigned to you",
                    body=f"{admin.name} assigned you: {ticket.subject}",
                    link=f"/admin/tickets/{ticket.id}",
                )
        ticket.assigned_admin_id = new_id
    if changes.get("status") and changes["status"] != ticket.status:
        ticket.status = changes["status"]
        ticket.closed_at = _now() if ticket.status == TicketStatus.Closed else None
        if ticket.status == TicketStatus.Closed:
            await _tell_shop(
                session,
                ticket,
                title=f"Ticket #{ticket.number} was closed",
                body=f"{ticket.subject}. Reply to it any time to open it again.",
                email=False,
            )
    await _commit_and_send(session)
    return await _detail(session, ticket, admin_view=True)


async def assignees(session: AsyncSession) -> list[Assignee]:
    admins = await session.scalars(
        select(PlatformAdmin).where(PlatformAdmin.is_active).order_by(PlatformAdmin.name)
    )
    return [Assignee(id=a.id, name=a.name, role=a.role) for a in admins]


# ----- shared -----


async def _rows(session: AsyncSession, tickets: list[Ticket], *, admin_view: bool) -> list[TicketRow]:
    if not tickets:
        return []
    ids = [t.id for t in tickets]
    counted = select(TicketMessage.ticket_id, func.count(TicketMessage.id)).where(
        TicketMessage.ticket_id.in_(ids)
    )
    if not admin_view:
        counted = counted.where(TicketMessage.internal.is_(False))
    messages = dict((await session.execute(counted.group_by(TicketMessage.ticket_id))).all())
    businesses: dict[uuid.UUID, str] = {}
    admins: dict[uuid.UUID, str] = {}
    users: dict[uuid.UUID, str] = {}
    if admin_view:
        businesses = dict(
            (
                await session.execute(
                    select(Business.id, Business.name).where(
                        Business.id.in_({t.business_id for t in tickets})
                    )
                )
            ).all()
        )
        admin_ids = {t.assigned_admin_id for t in tickets if t.assigned_admin_id}
        if admin_ids:
            admins = dict(
                (
                    await session.execute(
                        select(PlatformAdmin.id, PlatformAdmin.name).where(PlatformAdmin.id.in_(admin_ids))
                    )
                ).all()
            )
    user_ids = {t.created_by_id for t in tickets if t.created_by_id}
    if user_ids:
        users = dict((await session.execute(select(User.id, User.name).where(User.id.in_(user_ids)))).all())
    return [
        TicketRow(
            id=t.id,
            number=t.number,
            subject=t.subject,
            category=t.category,
            priority=t.priority,
            status=t.status,
            created_at=_utc(t.created_at),
            last_message_at=_utc(t.last_message_at),
            closed_at=_utc(t.closed_at),
            messages=messages.get(t.id, 0),
            business_id=t.business_id if admin_view else None,
            business_name=businesses.get(t.business_id) if admin_view else None,
            assigned_admin_id=t.assigned_admin_id if admin_view else None,
            assigned_admin_name=admins.get(t.assigned_admin_id)
            if admin_view and t.assigned_admin_id
            else None,
            created_by_name=users.get(t.created_by_id) if t.created_by_id else None,
            **(_sla(t) if admin_view else {}),
        )
        for t in tickets
    ]


def _sla(ticket: Ticket) -> dict[str, object]:
    due = reply_due(ticket)
    return {
        "waiting_since": _utc(ticket.last_message_at) if due else None,
        "reply_due_at": due,
        "overdue": bool(due and due < _now()),
    }


# ----- canned replies -----


async def canned_replies(
    session: AsyncSession,
    *,
    q: str | None = None,
    sort: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[CannedReplyOut], int]:
    query = select(CannedReply)
    if (match := search_filter(q, CannedReply.title, CannedReply.body)) is not None:
        query = query.where(match)
    query = apply_sort(
        query,
        sort,
        {"title": func.lower(CannedReply.title), "updated": CannedReply.updated_at},
        "title",
        CannedReply.id,
    )
    rows, total = await page_of(session, query, page, page_size)
    return [CannedReplyOut.model_validate(r) for r in rows], total


async def save_canned_reply(
    session: AsyncSession, admin: PlatformAdmin, data: CannedReplyIn, reply_id: uuid.UUID | None = None
) -> CannedReplyOut:
    if reply_id is None:
        reply = CannedReply(title=data.title.strip(), body=data.body.strip(), updated_by=admin.name)
        session.add(reply)
    else:
        found = await session.get(CannedReply, reply_id)
        if found is None:
            raise AppError(404, "not_found", "Ready reply not found.")
        reply = found
        reply.title, reply.body, reply.updated_by = data.title.strip(), data.body.strip(), admin.name
    await session.commit()
    await session.refresh(reply)
    return CannedReplyOut.model_validate(reply)


async def delete_canned_reply(session: AsyncSession, reply_id: uuid.UUID) -> None:
    reply = await session.get(CannedReply, reply_id)
    if reply is not None:
        await session.delete(reply)
        await session.commit()


async def _detail(session: AsyncSession, ticket: Ticket, *, admin_view: bool) -> TicketDetail:
    row = (await _rows(session, [ticket], admin_view=admin_view))[0]
    query = select(TicketMessage).where(TicketMessage.ticket_id == ticket.id)
    if not admin_view:
        query = query.where(TicketMessage.internal.is_(False))
    thread = await session.scalars(query.order_by(TicketMessage.created_at))
    return TicketDetail(**row.model_dump(), thread=[MessageOut.model_validate(m) for m in thread])
