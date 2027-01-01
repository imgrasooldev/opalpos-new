import uuid
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.business.models import Branch, Business
from app.modules.catalog.models import Category, Product, ProductCategory
from app.modules.offers.engine import runs_at
from app.modules.offers.models import Offer, SaleOffer
from app.modules.offers.schemas import OfferIn, OfferOut, Target

MAX_OFFERS = 200


async def _now(session: AsyncSession, business_id: uuid.UUID) -> datetime:
    business = await session.get(Business, business_id)
    return datetime.now(UTC).astimezone(ZoneInfo(business.timezone if business else "America/New_York"))


async def running(
    session: AsyncSession, business_id: uuid.UUID, branch_id: uuid.UUID, at: datetime | None = None
) -> list[Offer]:
    """Offers on right now (or `at` that time) at a location, oldest first."""
    rows = await session.scalars(
        select(Offer)
        .where(Offer.business_id == business_id, Offer.is_active)
        .order_by(Offer.created_at, Offer.id)
    )
    found = [o for o in rows if o.branch_ids is None or str(branch_id) in o.branch_ids]
    if not found:
        return []
    now = await _now(session, business_id)
    if at is not None:
        now = at.astimezone(now.tzinfo)
    return [o for o in found if runs_at(o, now)]


async def covers(session: AsyncSession, business_id: uuid.UUID, offers: list[Offer]) -> list[set[str] | None]:
    """Per offer: the category and product ids it is for (sub-categories too); None = everything."""
    chosen = {i for o in offers if o.applies_to == "categories" for i in o.target_ids}
    below: dict[str, list[str]] = {}
    if chosen:
        for child, parent in await session.execute(
            select(Category.id, Category.parent_id).where(
                Category.business_id == business_id, Category.parent_id.is_not(None)
            )
        ):
            below.setdefault(str(parent), []).append(str(child))
    found = [
        None
        if o.applies_to == "all"
        else {
            i for t in o.target_ids for i in [t, *(below.get(t, []) if o.applies_to == "categories" else [])]
        }
        for o in offers
    ]
    # Items that have the category as one of their other categories are named one by one.
    if chosen:
        wide = chosen | {child for parent in chosen for child in below.get(parent, [])}
        also: dict[str, set[str]] = {}
        for category, product in await session.execute(
            select(ProductCategory.category_id, ProductCategory.product_id).where(
                ProductCategory.category_id.in_([uuid.UUID(i) for i in wide])
            )
        ):
            also.setdefault(str(category), set()).add(str(product))
        for offer, ids in zip(offers, found, strict=True):
            if ids is not None and offer.applies_to == "categories":
                ids |= {p for i in list(ids) for p in also.get(i, ())}
    return found


def _status(offer: Offer, now: datetime) -> str:
    if not offer.is_active:
        return "off"
    if offer.ends_on and now.date() > offer.ends_on:
        return "ended"
    if offer.starts_on and now.date() < offer.starts_on:
        return "scheduled"
    return "on"


async def _out(session: AsyncSession, user: User, rows: list[Offer]) -> list[OfferOut]:
    now = await _now(session, user.business_id)

    def ids(kind: str) -> set[uuid.UUID]:
        return {uuid.UUID(i) for o in rows if o.applies_to == kind for i in o.target_ids}

    names: dict[str, str] = {}
    for model, wanted in ((Category, ids("categories")), (Product, ids("products"))):
        if wanted:
            found = await session.execute(
                select(model.id, model.name).where(
                    model.business_id == user.business_id, model.id.in_(wanted)
                )
            )
            names |= {str(i): n for i, n in found}
    places = {
        str(i): n
        for i, n in await session.execute(
            select(Branch.id, Branch.name).where(Branch.business_id == user.business_id).order_by(Branch.name)
        )
    }
    used = {
        i: (count, total)
        for i, count, total in await session.execute(
            select(SaleOffer.offer_id, func.count(), func.sum(SaleOffer.amount))
            .where(SaleOffer.offer_id.in_([o.id for o in rows]))
            .group_by(SaleOffer.offer_id)
        )
    }
    return [
        OfferOut(
            id=o.id,
            name=o.name,
            kind=o.kind,
            value=o.value,
            buy_qty=o.buy_qty,
            get_qty=o.get_qty,
            applies_to=o.applies_to,
            targets=[Target(id=uuid.UUID(i), name=names[i]) for i in o.target_ids if i in names],
            branch_ids=None if o.branch_ids is None else [uuid.UUID(i) for i in o.branch_ids if i in places],
            locations=[] if o.branch_ids is None else [n for i, n in places.items() if i in o.branch_ids],
            starts_on=o.starts_on,
            ends_on=o.ends_on,
            days=o.days,
            from_time=o.from_time,
            to_time=o.to_time,
            is_active=o.is_active,
            status=_status(o, now),
            sales=used.get(o.id, (0, None))[0],
            saved=used.get(o.id, (0, None))[1] or Decimal(0),
        )
        for o in rows
    ]


async def list_offers(session: AsyncSession, user: User) -> list[OfferOut]:
    rows = await session.scalars(
        select(Offer).where(Offer.business_id == user.business_id).order_by(func.lower(Offer.name))
    )
    return await _out(session, user, list(rows))


async def _get(session: AsyncSession, user: User, offer_id: uuid.UUID) -> Offer:
    row = await session.get(Offer, offer_id)
    if row is None or row.business_id != user.business_id:
        raise AppError(404, "not_found", "Discount not found.")
    return row


async def save_offer(
    session: AsyncSession, user: User, data: OfferIn, offer_id: uuid.UUID | None = None
) -> OfferOut:
    row = await _get(session, user, offer_id) if offer_id else None
    same = select(Offer.id).where(
        Offer.business_id == user.business_id, func.lower(Offer.name) == data.name.lower()
    )
    if offer_id:
        same = same.where(Offer.id != offer_id)
    if await session.scalar(same):
        raise AppError(409, "name_taken", f"A discount called {data.name} already exists.")
    targets = list(dict.fromkeys(data.target_ids)) if data.applies_to != "all" else []
    if targets:
        model = Category if data.applies_to == "categories" else Product
        count = await session.scalar(
            select(func.count(model.id)).where(model.business_id == user.business_id, model.id.in_(targets))
        )
        if count != len(targets):
            what = "category" if data.applies_to == "categories" else "product"
            raise AppError(404, "not_found", f"A chosen {what} was not found.")
    branches = None if data.branch_ids is None else list(dict.fromkeys(data.branch_ids))
    if branches is not None:
        count = await session.scalar(
            select(func.count(Branch.id)).where(
                Branch.business_id == user.business_id, Branch.id.in_(branches)
            )
        )
        if count != len(branches):
            raise AppError(404, "not_found", "A chosen location was not found.")
    if row is None:
        total = await session.scalar(
            select(func.count(Offer.id)).where(Offer.business_id == user.business_id)
        )
        if (total or 0) >= MAX_OFFERS:
            raise AppError(409, "too_many", f"A shop can have up to {MAX_OFFERS} discounts.")
        row = Offer(business_id=user.business_id)
        session.add(row)
    row.name = data.name
    row.kind = data.kind
    row.value = data.value
    row.buy_qty = data.buy_qty if data.kind in ("bundle", "buy_get") else 1
    row.get_qty = data.get_qty if data.kind == "buy_get" else 0
    row.applies_to = data.applies_to
    row.target_ids = [str(i) for i in targets]
    row.branch_ids = None if branches is None else [str(i) for i in branches]
    row.starts_on, row.ends_on = data.starts_on, data.ends_on
    row.days = sorted(set(data.days)) if len(set(data.days)) < 7 else []
    row.from_time, row.to_time = data.from_time, data.to_time
    row.is_active = data.is_active
    await session.commit()
    return (await _out(session, user, [row]))[0]


async def delete_offer(session: AsyncSession, user: User, offer_id: uuid.UUID) -> None:
    await session.delete(await _get(session, user, offer_id))
    await session.commit()
