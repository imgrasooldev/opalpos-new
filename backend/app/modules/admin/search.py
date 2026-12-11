"""One search box for the SaaS admin: shops, people, invoices and tickets.

Every word typed must match somewhere (in any order), so "nine cloud" finds Cloud Nine Smoke Shop.
A pasted store address (https://cloud-nine.opalpossystems.com) finds its shop. The best matches come first:
exact name, then names that start with the words, then the rest.
"""

import re
from collections.abc import Callable, Sequence
from typing import Literal
from urllib.parse import urlencode

from pydantic import BaseModel
from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.core.config import get_settings
from app.modules.admin.models import AdminRole, PlatformAdmin
from app.modules.auth.models import User
from app.modules.billing.invoices import money
from app.modules.billing.models import Invoice
from app.modules.business.models import Business
from app.modules.support.models import Ticket

PER_GROUP = 5
# Rows looked at per group before the best five are picked.
CANDIDATES = 50
MAX_WORDS = 6


class SearchHit(BaseModel):
    kind: Literal["shop", "person", "invoice", "ticket"]
    title: str
    subtitle: str | None = None
    link: str


class SearchOut(BaseModel):
    query: str
    hits: list[SearchHit]


def _digits(column: InstrumentedAttribute[str | None]) -> ColumnElement[str | None]:
    """A stored phone without its punctuation, so typed digits match "(202) 555-0123"."""
    bare: ColumnElement[str | None] = func.replace(column, "(", "")
    for mark in (")", " ", "-", ".", "+"):
        bare = func.replace(bare, mark, "")
    return bare


def _clean(q: str) -> str:
    """Lower case; a pasted web address becomes the shop's slug."""
    text = q.strip().lower()
    text = re.sub(r"^https?://", "", text).removeprefix("www.").rstrip("/")
    domain = get_settings().store_domain.lower()
    if domain and text.endswith("." + domain):
        text = text[: -len(domain) - 1]
    return text


def _like(word: str) -> str:
    escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _all_words(words: list[str], columns: Sequence[InstrumentedAttribute[str | None]]) -> ColumnElement[bool]:
    """Every word is found in at least one of the columns."""
    return and_(*(or_(*(c.ilike(_like(w), escape="\\") for c in columns)) for w in words))


def _rank(name: str, text: str, words: list[str]) -> tuple[int, str]:
    lowered = name.lower()
    if lowered == text:
        score = 0
    elif lowered.startswith(text):
        score = 1
    elif all(re.search(rf"(^|\W){re.escape(w)}", lowered) for w in words):
        score = 2
    elif all(w in lowered for w in words):
        score = 3
    else:
        score = 4
    return score, lowered


def _best[T](rows: Sequence[T], name_of: Callable[[T], str], text: str, words: list[str]) -> list[T]:
    return sorted(rows, key=lambda row: _rank(name_of(row), text, words))[:PER_GROUP]


async def search(session: AsyncSession, admin: PlatformAdmin, q: str) -> SearchOut:
    """Shops (name, web address, email, phone), people (name, username, email, phone, their shop),
    invoices (number or shop; billing admins only) and tickets (#number, subject or shop)."""
    text = _clean(q)
    if len(text) < 2:
        return SearchOut(query=q.strip(), hits=[])
    words = text.split()[:MAX_WORDS]
    digits = re.sub(r"\D", "", text)
    # A phone number typed any way: (202) 555-0123, 202.555.0123, 2025550123.
    phone = digits if len(digits) >= 4 and re.fullmatch(r"[\d\s().+-]+", text) else None
    hits: list[SearchHit] = []

    shop_match = _all_words(words, [Business.name, Business.slug, Business.email])
    if phone:
        shop_match = or_(shop_match, _digits(Business.phone).ilike(_like(phone), escape="\\"))
    shops = list(await session.scalars(select(Business).where(shop_match).limit(CANDIDATES)))
    for shop in _best(shops, lambda s: s.name, text, words):
        hits.append(
            SearchHit(
                kind="shop",
                title=shop.name,
                subtitle=" · ".join(p for p in (shop.slug, shop.email, shop.phone) if p),
                link=f"/admin/businesses/{shop.id}",
            )
        )

    people_match = _all_words(words, [User.name, User.username, User.email, Business.name])
    if phone:
        people_match = or_(people_match, _digits(User.phone).ilike(_like(phone), escape="\\"))
    people = (
        await session.execute(
            select(User, Business.name)
            .join(Business, Business.id == User.business_id)
            .where(people_match)
            .limit(CANDIDATES)
        )
    ).all()
    for user, shop_name in _best(people, lambda row: row[0].name, text, words):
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
        invoices = list(
            await session.scalars(
                select(Invoice)
                .where(_all_words(words, [Invoice.number, Invoice.business_name]))
                .order_by(Invoice.created_at.desc())
                .limit(PER_GROUP)
            )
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
    ticket_match: ColumnElement[bool] = _all_words(words, [Ticket.subject, Business.name])
    if number.isdigit() and len(number) < 10:
        ticket_match = or_(ticket_match, Ticket.number == int(number))
    tickets = await session.execute(
        select(Ticket, Business.name)
        .join(Business, Business.id == Ticket.business_id)
        .where(ticket_match)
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
    return SearchOut(query=q.strip(), hits=hits)
