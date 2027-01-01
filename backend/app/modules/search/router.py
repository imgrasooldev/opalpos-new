"""The shop's header search: items (name, SKU, barcode), customers (name, phone, email, company)
and staff (name, username, email, phone). Each group only for people allowed to see it.

Every word typed must match somewhere, in any order; the best matches come first.
"""

import re
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import or_, select

from app.modules.admin.search import CANDIDATES, MAX_WORDS, _all_words, _best, _digits, _like
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.models import User
from app.modules.catalog.models import Product, Variant
from app.modules.catalog.packs import has_code
from app.modules.customers.models import Customer
from app.modules.team.permissions import permissions_of

router = APIRouter(tags=["search"])


class SearchHit(BaseModel):
    kind: Literal["item", "customer", "person"]
    title: str
    subtitle: str | None = None
    link: str


class SearchOut(BaseModel):
    query: str
    hits: list[SearchHit]


def _customer_name(customer: Customer) -> str:
    name = " ".join(p for p in (customer.first_name, customer.last_name) if p)
    return name or customer.company or customer.phone or customer.email or "Customer"


@router.get("/search", response_model=SearchOut)
async def search(
    user: CurrentUser, session: SessionDep, q: Annotated[str, Query(max_length=100)] = ""
) -> SearchOut:
    """At least 2 characters. Up to 5 hits per group."""
    text = q.strip().lower()
    if len(text) < 2:
        return SearchOut(query=q.strip(), hits=[])
    words = text.split()[:MAX_WORDS]
    digits = re.sub(r"\D", "", text)
    phone = digits if len(digits) >= 4 and re.fullmatch(r"[\d\s().+-]+", text) else None
    allowed = set(await permissions_of(session, user))
    business = user.business_id
    hits: list[SearchHit] = []

    if "products.view" in allowed:
        code = Variant.sku.ilike(_like(text), escape="\\") | Variant.barcode.ilike(_like(text), escape="\\")
        code = code | has_code(business, text)
        rows = (
            await session.execute(
                select(Product, Variant.sku)
                .outerjoin(Variant, Variant.product_id == Product.id)
                .where(Product.business_id == business, or_(_all_words(words, [Product.name]), code))
                .limit(CANDIDATES)
            )
        ).all()
        seen: dict[object, tuple[Product, str | None]] = {}
        for product, sku in rows:
            seen.setdefault(product.id, (product, sku))
        for product, sku in _best(list(seen.values()), lambda row: row[0].name, text, words):
            hits.append(
                SearchHit(
                    kind="item",
                    title=product.name,
                    subtitle=" · ".join(
                        p for p in (sku and f"SKU {sku}", None if product.is_active else "Off") if p
                    )
                    or None,
                    link=f"/items/{product.id}",
                )
            )

    if "customers.view" in allowed:
        match = _all_words(words, [Customer.first_name, Customer.last_name, Customer.email, Customer.company])
        if phone:
            match = or_(match, _digits(Customer.phone).ilike(_like(phone), escape="\\"))
        customers = list(
            await session.scalars(
                select(Customer).where(Customer.business_id == business, match).limit(CANDIDATES)
            )
        )
        for customer in _best(customers, _customer_name, text, words):
            hits.append(
                SearchHit(
                    kind="customer",
                    title=_customer_name(customer),
                    subtitle=" · ".join(p for p in (customer.phone, customer.email) if p) or None,
                    link=f"/customers/{customer.id}",
                )
            )

    if "users.view" in allowed:
        match = _all_words(words, [User.name, User.username, User.email])
        if phone:
            match = or_(match, _digits(User.phone).ilike(_like(phone), escape="\\"))
        people = list(
            await session.scalars(select(User).where(User.business_id == business, match).limit(CANDIDATES))
        )
        for person in _best(people, lambda p: p.name, text, words):
            hits.append(
                SearchHit(
                    kind="person",
                    title=person.name,
                    subtitle=" · ".join(
                        p for p in (f"@{person.username}", None if person.is_active else "Inactive") if p
                    ),
                    link="/users",
                )
            )
    return SearchOut(query=q.strip(), hits=hits)
