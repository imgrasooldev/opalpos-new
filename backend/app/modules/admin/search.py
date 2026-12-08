"""One search box for the SaaS admin: shops, people, invoices and tickets."""

import re
from typing import Literal
from urllib.parse import urlencode

from pydantic import BaseModel
from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.models import AdminRole, PlatformAdmin
from app.modules.auth.models import User
from app.modules.billing.invoices import money
from app.modules.billing.models import Invoice
from app.modules.business.models import Business
from app.modules.support.models import Ticket

PER_GROUP = 5


class SearchHit(BaseModel):
    kind: Literal["shop", "person", "invoice", "ticket"]
    title: str
    subtitle: str | None = None
    link: str


class SearchOut(BaseModel):
    query: str
    hits: list[SearchHit]


async def search(session: AsyncSession, admin: PlatformAdmin, q: str) -> SearchOut:
    """Shops (name, web address, email, phone), people (name, username, email, phone),
    invoices (number; billing admins only) and tickets (#number or subject)."""
    text = q.strip()
    if len(text) < 2:
        return SearchOut(query=text, hits=[])
    like = f"%{text}%"
    digits = re.sub(r"\D", "", text)
    phone_like = f"%{digits}%" if len(digits) >= 4 else None
    hits: list[SearchHit] = []

    shop_match = [Business.name.ilike(like), Business.slug.ilike(like), Business.email.ilike(like)]
    if phone_like:
        shop_match.append(Business.phone.ilike(phone_like))
    for shop in await session.scalars(
        select(Business).where(or_(*shop_match)).order_by(Business.name).limit(PER_GROUP)
    ):
        hits.append(
            SearchHit(
                kind="shop",
                title=shop.name,
                subtitle=" · ".join(p for p in (shop.slug, shop.email, shop.phone) if p),
                link=f"/admin/businesses/{shop.id}",
            )
        )

    people_match = [User.name.ilike(like), User.username.ilike(like), User.email.ilike(like)]
    if phone_like:
        people_match.append(User.phone.ilike(phone_like))
    people = await session.execute(
        select(User, Business.name)
        .join(Business, Business.id == User.business_id)
        .where(or_(*people_match))
        .order_by(User.name)
        .limit(PER_GROUP)
    )
    for user, shop_name in people.all():
        hits.append(
            SearchHit(
                kind="person",
                title=user.name,
                subtitle=" · ".join(
                    p for p in (f"{user.role.title()} at {shop_name}", user.email, user.phone) if p
                ),
                link=f"/admin/businesses/{user.business_id}",
            )
        )

    if admin.role in (AdminRole.SuperAdmin, AdminRole.Billing):
        invoices = await session.scalars(
            select(Invoice)
            .where(or_(Invoice.number.ilike(like), Invoice.business_name.ilike(like)))
            .order_by(Invoice.created_at.desc())
            .limit(PER_GROUP)
        )
        for invoice in invoices:
            link = "/admin/billing"
            if invoice.business_id:
                link += "?" + urlencode({"business": invoice.business_id, "name": invoice.business_name})
            hits.append(
                SearchHit(
                    kind="invoice",
                    title=f"{invoice.number}: {money(invoice.amount_cents)}",
                    subtitle=f"{invoice.business_name} · {invoice.status}",
                    link=link,
                )
            )

    number = text.lstrip("#")
    ticket_match: list[ColumnElement[bool]] = [Ticket.subject.ilike(like)]
    if number.isdigit() and len(number) < 10:
        ticket_match.append(Ticket.number == int(number))
    tickets = await session.execute(
        select(Ticket, Business.name)
        .join(Business, Business.id == Ticket.business_id)
        .where(or_(*ticket_match))
        .order_by(Ticket.last_message_at.desc())
        .limit(PER_GROUP)
    )
    for ticket, shop_name in tickets.all():
        hits.append(
            SearchHit(
                kind="ticket",
                title=f"#{ticket.number} {ticket.subject}",
                subtitle=f"{shop_name} · {ticket.status}",
                link=f"/admin/tickets/{ticket.id}",
            )
        )
    return SearchOut(query=text, hits=hits)
