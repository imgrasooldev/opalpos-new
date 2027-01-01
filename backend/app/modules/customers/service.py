"""Customer directory: customers, groups, marketing consent and the public sign-up form."""

import re
import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import ColumnElement, Select, delete, extract, func, or_, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.business import stores
from app.modules.business.models import Business
from app.modules.catalog.models import PriceList
from app.modules.customers.models import Customer, CustomerGroup, CustomerGroupMember
from app.modules.customers.schemas import (
    CustomerBulk,
    CustomerIn,
    CustomerOut,
    CustomerPage,
    CustomerRow,
    GroupIn,
    GroupOut,
    SignupIn,
    SignupInfo,
    age_on,
)

MAX_GROUPS = 100
# Sign-ups a shop takes from its public form in an hour (stops a script filling the list).
SIGNUPS_PER_HOUR = 60
SIGNUP_AGE = 21

Sort = Literal["name", "-name", "-created", "created"]
Marketing = Literal["email", "sms", "none"]


def show_phone(phone: str | None) -> str | None:
    if phone and re.fullmatch(r"[0-9]{10}", phone):
        return f"({phone[:3]}) {phone[3:6]}-{phone[6:]}"
    return phone


def display_name(c: Customer) -> str:
    name = " ".join(x for x in (c.first_name, c.last_name) if x)
    return name or c.company or show_phone(c.phone) or c.email or "Customer"


def _now() -> datetime:
    return datetime.now(UTC)


# ---------- Groups ----------


async def _group_counts(session: AsyncSession, business_id: uuid.UUID) -> dict[uuid.UUID, int]:
    rows = await session.execute(
        select(CustomerGroupMember.group_id, func.count())
        .join(CustomerGroup, CustomerGroup.id == CustomerGroupMember.group_id)
        .where(CustomerGroup.business_id == business_id)
        .group_by(CustomerGroupMember.group_id)
    )
    return {group_id: count for group_id, count in rows}


async def list_groups(session: AsyncSession, user: User) -> list[GroupOut]:
    counts = await _group_counts(session, user.business_id)
    rows = await session.scalars(
        select(CustomerGroup)
        .where(CustomerGroup.business_id == user.business_id)
        .order_by(func.lower(CustomerGroup.name))
    )
    names = {
        i: name
        for i, name in await session.execute(
            select(PriceList.id, PriceList.name).where(PriceList.business_id == user.business_id)
        )
    }
    return [
        GroupOut(
            id=g.id,
            name=g.name,
            members=counts.get(g.id, 0),
            price_list_id=g.price_list_id,
            price_list=names.get(g.price_list_id) if g.price_list_id else None,
        )
        for g in rows
    ]


async def _group(session: AsyncSession, user: User, group_id: uuid.UUID) -> CustomerGroup:
    group = await session.get(CustomerGroup, group_id)
    if group is None or group.business_id != user.business_id:
        raise AppError(404, "not_found", "Group not found.")
    return group


async def save_group(
    session: AsyncSession, user: User, data: GroupIn, group_id: uuid.UUID | None = None
) -> GroupOut:
    group = await _group(session, user, group_id) if group_id else None
    price_list = await session.get(PriceList, data.price_list_id) if data.price_list_id else None
    if data.price_list_id and (price_list is None or price_list.business_id != user.business_id):
        raise AppError(404, "not_found", "Selling price group not found.")
    taken = await session.scalar(
        select(CustomerGroup.id).where(
            CustomerGroup.business_id == user.business_id,
            func.lower(CustomerGroup.name) == data.name.lower(),
            CustomerGroup.id != group_id if group_id else true(),
        )
    )
    if taken:
        raise AppError(409, "name_taken", "A group with this name already exists.")
    if group is None:
        total = await session.scalar(
            select(func.count(CustomerGroup.id)).where(CustomerGroup.business_id == user.business_id)
        )
        if (total or 0) >= MAX_GROUPS:
            raise AppError(409, "too_many", f"A shop can have up to {MAX_GROUPS} groups.")
        group = CustomerGroup(business_id=user.business_id)
        session.add(group)
    group.name = data.name
    if "price_list_id" in data.model_fields_set:
        group.price_list_id = data.price_list_id
    await session.commit()
    if price_list is None and group.price_list_id:
        price_list = await session.get(PriceList, group.price_list_id)
    counts = await _group_counts(session, user.business_id)
    return GroupOut(
        id=group.id,
        name=group.name,
        members=counts.get(group.id, 0),
        price_list_id=group.price_list_id,
        price_list=price_list.name if price_list else None,
    )


async def delete_group(session: AsyncSession, user: User, group_id: uuid.UUID) -> None:
    group = await _group(session, user, group_id)
    await session.execute(delete(CustomerGroupMember).where(CustomerGroupMember.group_id == group.id))
    await session.delete(group)
    await session.commit()


# ---------- Customers ----------


async def _check(session: AsyncSession, user: User, data: CustomerIn, customer_id: uuid.UUID | None) -> None:
    if data.price_list_id:
        price_list = await session.get(PriceList, data.price_list_id)
        if price_list is None or price_list.business_id != user.business_id:
            raise AppError(404, "not_found", "Selling price group not found.")
    if data.group_ids:
        found = await session.scalar(
            select(func.count(CustomerGroup.id)).where(
                CustomerGroup.business_id == user.business_id, CustomerGroup.id.in_(set(data.group_ids))
            )
        )
        if found != len(set(data.group_ids)):
            raise AppError(404, "not_found", "Group not found.")
    for field, code, what in (("phone", "phone_taken", "phone number"), ("email", "email_taken", "email")):
        value = getattr(data, field)
        if not value:
            continue
        other = await session.scalar(
            select(Customer).where(
                Customer.business_id == user.business_id,
                getattr(Customer, field) == value,
                Customer.id != customer_id if customer_id else true(),
            )
        )
        if other is not None:
            raise AppError(409, code, f"{display_name(other)} already has this {what}.")


async def _group_ids(
    session: AsyncSession, customer_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[uuid.UUID]]:
    rows = await session.execute(
        select(CustomerGroupMember.customer_id, CustomerGroupMember.group_id).where(
            CustomerGroupMember.customer_id.in_(customer_ids)
        )
    )
    found: dict[uuid.UUID, list[uuid.UUID]] = {}
    for customer_id, group_id in rows:
        found.setdefault(customer_id, []).append(group_id)
    return found


async def customer_out(session: AsyncSession, c: Customer) -> CustomerOut:
    groups = await _group_ids(session, [c.id])
    return CustomerOut(
        id=c.id,
        name=display_name(c),
        first_name=c.first_name,
        last_name=c.last_name,
        phone=c.phone,
        email=c.email,
        birthday=c.birthday,
        age=age_on(c.birthday, date.today()) if c.birthday else None,
        company=c.company,
        address=c.address,
        address_line2=c.address_line2,
        city=c.city,
        state=c.state,
        postal_code=c.postal_code,
        note=c.note,
        price_list_id=c.price_list_id,
        tax_exempt=c.tax_exempt,
        tax_exempt_id=c.tax_exempt_id,
        email_marketing=c.email_marketing,
        sms_marketing=c.sms_marketing,
        marketing_updated_at=c.marketing_updated_at,
        source=c.source,
        id_checked_at=c.id_checked_at,
        points=c.points or 0,
        group_ids=groups.get(c.id, []),
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


FIELDS = (
    "first_name",
    "last_name",
    "phone",
    "email",
    "birthday",
    "company",
    "address",
    "address_line2",
    "city",
    "state",
    "postal_code",
    "note",
    "price_list_id",
    "tax_exempt",
    "tax_exempt_id",
)


def _apply(c: Customer, data: CustomerIn) -> None:
    for field in FIELDS:
        value = getattr(data, field)
        setattr(c, field, (value.strip() or None) if isinstance(value, str) else value)
    if not data.tax_exempt:
        c.tax_exempt_id = None
    set_marketing(c, email=data.email_marketing, sms=data.sms_marketing)
    if data.id_checked:
        c.id_checked_at = _now()


def set_marketing(c: Customer, *, email: bool, sms: bool) -> None:
    if (c.email_marketing, c.sms_marketing) != (email, sms) or (
        c.marketing_updated_at is None and (email or sms)
    ):
        c.email_marketing, c.sms_marketing = email, sms
        c.marketing_updated_at = _now()


async def _set_groups(session: AsyncSession, customer_id: uuid.UUID, group_ids: Sequence[uuid.UUID]) -> None:
    await session.execute(delete(CustomerGroupMember).where(CustomerGroupMember.customer_id == customer_id))
    session.add_all(CustomerGroupMember(customer_id=customer_id, group_id=g) for g in set(group_ids))


async def _commit(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:  # Two people saving the same phone / email at once.
        await session.rollback()
        raise AppError(
            409, "customer_exists", "A customer with this phone number or email already exists."
        ) from exc


async def create_customer(session: AsyncSession, user: User, data: CustomerIn) -> CustomerOut:
    await _check(session, user, data, None)
    c = Customer(business_id=user.business_id, source=data.source)
    _apply(c, data)
    session.add(c)
    await session.flush()
    await _set_groups(session, c.id, data.group_ids)
    await _commit(session)
    return await customer_out(session, c)


async def get_customer(session: AsyncSession, user: User, customer_id: uuid.UUID) -> Customer:
    c = await session.get(Customer, customer_id)
    if c is None or c.business_id != user.business_id:
        raise AppError(404, "not_found", "Customer not found.")
    return c


async def update_customer(
    session: AsyncSession, user: User, customer_id: uuid.UUID, data: CustomerIn
) -> CustomerOut:
    c = await get_customer(session, user, customer_id)
    await _check(session, user, data, c.id)
    _apply(c, data)
    await _set_groups(session, c.id, data.group_ids)
    await _commit(session)
    await session.refresh(c)
    return await customer_out(session, c)


async def delete_customers(session: AsyncSession, user: User, ids: Sequence[uuid.UUID]) -> int:
    owned = list(
        await session.scalars(
            select(Customer.id).where(Customer.business_id == user.business_id, Customer.id.in_(ids))
        )
    )
    if owned:
        await session.execute(delete(CustomerGroupMember).where(CustomerGroupMember.customer_id.in_(owned)))
        await session.execute(delete(Customer).where(Customer.id.in_(owned)))
        await session.commit()
    return len(owned)


def _search(query: Select[Customer], text: str) -> Select[Customer]:
    text = text.strip().lower()
    digits = "".join(ch for ch in text if "0" <= ch <= "9")
    if len(digits) >= 3 and len(digits) >= len(text.replace(" ", "")) - 4:
        # Looks like a phone number: "555 0123", "(212) 555-0123", "+1 212...".
        if len(digits) == 11 and digits.startswith("1"):
            digits = digits[1:]
        return query.where(Customer.phone.like(f"%{digits}%"))
    for word in text.split()[:5]:
        like = f"%{word}%"
        query = query.where(
            or_(
                func.lower(Customer.first_name).like(like),
                func.lower(Customer.last_name).like(like),
                func.lower(Customer.email).like(like),
                func.lower(Customer.company).like(like),
            )
        )
    return query


async def list_customers(
    session: AsyncSession,
    user: User,
    *,
    search: str | None,
    group_id: uuid.UUID | None,
    marketing: Marketing | None,
    birthday_month: int | None,
    sort: Sort,
    page: int,
    page_size: int,
) -> CustomerPage:
    query = select(Customer).where(Customer.business_id == user.business_id)
    if search and search.strip():
        query = _search(query, search)
    if group_id:
        query = query.where(
            Customer.id.in_(
                select(CustomerGroupMember.customer_id).where(CustomerGroupMember.group_id == group_id)
            )
        )
    if marketing == "email":
        query = query.where(Customer.email_marketing)
    elif marketing == "sms":
        query = query.where(Customer.sms_marketing)
    elif marketing == "none":
        query = query.where(~Customer.email_marketing, ~Customer.sms_marketing)
    if birthday_month:
        query = query.where(extract("month", Customer.birthday) == birthday_month)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    name = func.lower(func.coalesce(Customer.first_name, Customer.company, Customer.email, Customer.phone))
    orders: dict[str, list[ColumnElement[Any]]] = {
        "name": [name, func.lower(func.coalesce(Customer.last_name, ""))],
        "-name": [name.desc(), func.lower(func.coalesce(Customer.last_name, "")).desc()],
        "-created": [Customer.created_at.desc()],
        "created": [Customer.created_at.asc()],
    }
    order = orders[sort]
    rows = list(
        await session.scalars(
            query.order_by(*order, Customer.id).offset((page - 1) * page_size).limit(page_size)
        )
    )
    groups = await _group_ids(session, [c.id for c in rows])
    names = {
        g.id: g.name
        for g in await session.scalars(
            select(CustomerGroup).where(CustomerGroup.business_id == user.business_id)
        )
    }
    return CustomerPage(
        items=[
            CustomerRow(
                id=c.id,
                name=display_name(c),
                phone=c.phone,
                email=c.email,
                company=c.company,
                birthday=c.birthday,
                groups=sorted((names[g] for g in groups.get(c.id, []) if g in names), key=str.lower),
                email_marketing=c.email_marketing,
                sms_marketing=c.sms_marketing,
                source=c.source,
                created_at=c.created_at,
            )
            for c in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


async def bulk(session: AsyncSession, user: User, data: CustomerBulk) -> int:
    if data.action == "delete":
        return await delete_customers(session, user, data.ids)
    assert data.group_id is not None
    group = await _group(session, user, data.group_id)
    owned = list(
        await session.scalars(
            select(Customer.id).where(Customer.business_id == user.business_id, Customer.id.in_(data.ids))
        )
    )
    members = set(
        await session.scalars(
            select(CustomerGroupMember.customer_id).where(
                CustomerGroupMember.group_id == group.id, CustomerGroupMember.customer_id.in_(owned)
            )
        )
    )
    if data.action == "add_group":
        new = [c for c in owned if c not in members]
        session.add_all(CustomerGroupMember(customer_id=c, group_id=group.id) for c in new)
        changed = len(new)
    else:
        await session.execute(
            delete(CustomerGroupMember).where(
                CustomerGroupMember.group_id == group.id, CustomerGroupMember.customer_id.in_(members)
            )
        )
        changed = len(members)
    await session.commit()
    return changed


# ---------- Sign-up form ----------


async def signup_enabled(session: AsyncSession, user: User) -> bool:
    business = await session.get(Business, user.business_id)
    return bool(business and business.customer_signup)


async def set_signup(session: AsyncSession, user: User, enabled: bool) -> bool:
    business = await session.get(Business, user.business_id)
    assert business is not None
    business.customer_signup = enabled
    await session.commit()
    return enabled


async def _open_store(session: AsyncSession, slug: str) -> Business:
    business = await stores.find_store(session, slug)
    if business is None:
        raise AppError(404, "store_not_found", "There is no store at this address.")
    return business


async def signup_info(session: AsyncSession, slug: str) -> SignupInfo:
    business = await _open_store(session, slug)
    return SignupInfo(name=business.name, enabled=business.customer_signup)


async def signup(session: AsyncSession, slug: str, data: SignupIn) -> None:
    """Join a shop's customer list. Says the same thing whether or not the person was already on it."""
    business = await _open_store(session, slug)
    if not business.customer_signup:
        raise AppError(404, "signup_closed", "This store isn't taking sign-ups online.")
    if data.website:
        return  # A bot filled in the hidden field.
    if age_on(data.birthday, date.today()) < SIGNUP_AGE:
        raise AppError(422, "under_21", f"You must be {SIGNUP_AGE} or older to join.")
    recent = await session.scalar(
        select(func.count(Customer.id)).where(
            Customer.business_id == business.id,
            Customer.source == "signup",
            Customer.created_at >= _now() - timedelta(hours=1),
        )
    )
    if (recent or 0) >= SIGNUPS_PER_HOUR:
        raise AppError(429, "too_many_signups", "Too many sign-ups right now. Please ask at the counter.")
    matches = [Customer.phone == data.phone] if data.phone else []
    if data.email:
        matches.append(Customer.email == data.email)
    existing = await session.scalar(
        select(Customer).where(Customer.business_id == business.id, or_(*matches))
    )
    if existing is not None:
        # Already a customer: only a "yes" to messages is taken; nothing else is changed.
        set_marketing(
            existing,
            email=existing.email_marketing or (data.email_marketing and existing.email == data.email),
            sms=existing.sms_marketing or (data.sms_marketing and existing.phone == data.phone),
        )
        await session.commit()
        return
    c = Customer(
        business_id=business.id,
        first_name=data.first_name,
        last_name=data.last_name,
        phone=data.phone,
        email=data.email,
        birthday=data.birthday,
        source="signup",
    )
    set_marketing(c, email=data.email_marketing, sms=data.sms_marketing)
    session.add(c)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
