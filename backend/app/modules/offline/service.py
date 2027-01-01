"""Data for a register to keep on the device.

The device asks with its own token, not a person's log-in: it must stay up to date while nobody is
logged in. So nothing here is secret from the people at the counter: no costs, no PINs, no customers.

Items are compared by version (a hash of what the register needs), not by "changed after": that also
finds deleted items, a new price list, or an item no longer sold at this location.
"""

import asyncio
import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addons.service import TIPS, has_addon
from app.modules.auth.deps import ensure_active
from app.modules.auth.models import Role, User
from app.modules.business.models import Branch, Business
from app.modules.catalog.models import (
    Category,
    PriceListPrice,
    Product,
    ProductBranch,
    ProductCategory,
    ProductModifierGroup,
    SavedDiscount,
    Unit,
    Variant,
)
from app.modules.catalog.modifiers import picks
from app.modules.catalog.packs import of_business, of_variants
from app.modules.catalog.pricing import location_price_list
from app.modules.catalog.schemas import PackOut, SavedDiscountOut
from app.modules.catalog.service import price_type
from app.modules.inventory.service import variant_name
from app.modules.offers.models import Offer
from app.modules.offers.service import covers
from app.modules.offline.schemas import (
    CategoryPick,
    ItemHere,
    ItemRef,
    ItemsOut,
    OfferHere,
    PersonHere,
    RegisterData,
    RegisterDataOut,
    TaxHere,
    VariantHere,
)
from app.modules.offline.sync import next_receipt, receipt_prefix
from app.modules.registers.models import Register
from app.modules.registers.service import branch_ids_for, register_of_device
from app.modules.sales.service import open_branch, rates_at, receipt_shop, rules_of
from app.modules.shop_settings.models import ShopSettings
from app.modules.shop_settings.schemas import ApprovalSettings, DrawerSettings
from app.modules.team.permissions import OWNER_ON_REGISTER, permissions_of


def _hash(value: Any) -> str:
    text = json.dumps(value, default=str, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:20]


async def _device(session: AsyncSession, token: str | None) -> tuple[Register, Branch, Business]:
    register = await register_of_device(session, token)
    business = await session.get(Business, register.business_id)
    ensure_active(business)
    assert business is not None
    return register, await open_branch(session, register), business


async def _rows(
    session: AsyncSession, branch: Branch, ids: Sequence[uuid.UUID] | None = None
) -> dict[uuid.UUID, list[Any]]:
    """The variants of everything sold at a location, by product; `ids` = only these."""
    some = [Product.id.in_(ids)] if ids is not None else []
    price_list = await location_price_list(session, branch.business_id, branch.id)
    rows = await session.stream(
        select(
            Product.id.label("product_id"),
            # A new picture changes the product row: this stands in for it.
            Product.updated_at,
            Product.name,
            Product.category_id,
            Product.option_names,
            Unit.abbreviation.label("unit"),
            Unit.allow_decimal,
            Product.age_restricted,
            Product.track_stock,
            Product.tax_ids,
            Variant.id.label("variant_id"),
            Variant.option_values,
            Variant.sku,
            Variant.barcode,
            func.coalesce(PriceListPrice.price, Variant.price).label("price"),
            Variant.volume_ml,
            Variant.available,
            Variant.age_restricted.label("checked"),
            Product.alternate_name,
            Product.color,
            Product.variable_price,
            Product.show_on_pos,
            Product.minimum_age,
        )
        .join(Variant, Variant.product_id == Product.id)
        .outerjoin(Unit, Unit.id == Product.unit_id)
        .outerjoin(
            PriceListPrice,
            (PriceListPrice.variant_id == Variant.id) & (PriceListPrice.price_list_id == price_list),
        )
        .where(
            Product.business_id == branch.business_id,
            Product.is_active,
            Variant.is_active,
            or_(
                Product.all_locations,
                Product.id.in_(select(ProductBranch.product_id).where(ProductBranch.branch_id == branch.id)),
            ),
            *some,
        )
        .order_by(Product.name, Product.id, Variant.sort_order, Variant.id)
    )
    found: dict[uuid.UUID, list[Any]] = {}
    # A part at a time, so a shop with thousands of items doesn't hold up everyone else's requests.
    async for part in rows.partitions(500):
        for row in part:
            found.setdefault(row[0], []).append(row)
        await asyncio.sleep(0)
    return found


Packs = dict[uuid.UUID, list[PackOut]]


@dataclass
class _Links:
    """Which modifier groups and other categories each product has."""

    groups: dict[uuid.UUID, list[uuid.UUID]]
    categories: dict[uuid.UUID, list[uuid.UUID]]

    def of(self, product_id: uuid.UUID) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
        return self.groups.get(product_id, []), self.categories.get(product_id, [])


async def _links(
    session: AsyncSession, business_id: uuid.UUID, ids: Sequence[uuid.UUID] | None = None
) -> _Links:
    async def load(table: Any, column: Any) -> dict[uuid.UUID, list[uuid.UUID]]:
        query = (
            select(table.product_id, column)
            .join(Product, Product.id == table.product_id)
            .where(Product.business_id == business_id)
            .order_by(table.product_id, column)
        )
        if ids is not None:
            query = query.where(table.product_id.in_(ids))
        found: dict[uuid.UUID, list[uuid.UUID]] = {}
        for product_id, other in await session.execute(query):
            found.setdefault(product_id, []).append(other)
        return found

    return _Links(
        groups=await load(ProductModifierGroup, ProductModifierGroup.group_id),
        categories=await load(ProductCategory, ProductCategory.category_id),
    )


def _version(rows: list[Any], links: tuple[list[uuid.UUID], list[uuid.UUID]], packs: Packs) -> str:
    """Straight from the rows: a shop can have thousands of items, and every register asks often."""
    # tuple(): a Row's own text cuts long values short, and a change past the cut would be missed.
    seen: tuple[Any, ...] = ([tuple(row) for row in rows], links)
    # Only when there are any, so other items keep the version registers already have.
    if own := [(str(row.variant_id), packs[row.variant_id]) for row in rows if row.variant_id in packs]:
        seen = (*seen, own)
    return hashlib.sha256(repr(seen).encode()).hexdigest()[:20]


async def _refs(found: dict[uuid.UUID, list[Any]], links: _Links, packs: Packs) -> list[ItemRef]:
    refs = []
    for at, (product_id, rows) in enumerate(found.items(), 1):
        refs.append(ItemRef(id=product_id, version=_version(rows, links.of(product_id), packs)))
        if at % 500 == 0:
            await asyncio.sleep(0)
    return refs


async def _offers(session: AsyncSession, branch: Branch) -> list[OfferHere]:
    """Every offer that is on for this location, also ones for later: the device looks at the clock itself."""
    rows = await session.scalars(
        select(Offer)
        .where(Offer.business_id == branch.business_id, Offer.is_active)
        .order_by(Offer.created_at, Offer.id)
    )
    here = [o for o in rows if o.branch_ids is None or str(branch.id) in o.branch_ids]
    ids = await covers(session, branch.business_id, here)
    return [
        OfferHere(
            id=offer.id,
            name=offer.name,
            kind=offer.kind,
            value=offer.value,
            buy_qty=offer.buy_qty,
            get_qty=offer.get_qty,
            covers=None if only is None else [uuid.UUID(i) for i in sorted(only)],
            starts_on=offer.starts_on,
            ends_on=offer.ends_on,
            days=offer.days or [],
            from_time=offer.from_time,
            to_time=offer.to_time,
        )
        for offer, only in zip(here, ids, strict=True)
    ]


async def _people(session: AsyncSession, branch: Branch) -> list[PersonHere]:
    users = list(
        await session.scalars(
            select(User)
            .where(User.business_id == branch.business_id, User.is_active, User.pin_hash.is_not(None))
            .order_by(User.name, User.id)
        )
    )
    places = await branch_ids_for(session, [u.id for u in users if u.role != Role.Owner])
    return [
        PersonHere(
            id=user.id,
            name=user.name,
            # The owner in with a PIN gets the counter only (see auth.deps).
            permissions=sorted(
                OWNER_ON_REGISTER if user.role == Role.Owner else await permissions_of(session, user)
            ),
        )
        for user in users
        if user.id not in places or branch.id in places[user.id]
    ]


async def register_data(session: AsyncSession, token: str | None, version: str | None) -> RegisterDataOut:
    register, branch, business = await _device(session, token)
    prefix = await receipt_prefix(session, register.id)
    rules = await rules_of(session, business.id)
    row = await session.get(ShopSettings, business.id)
    categories = await session.scalars(
        select(Category)
        .where(Category.business_id == business.id)
        .order_by(Category.sort_order, Category.name, Category.id)
    )
    discounts = await session.scalars(
        select(SavedDiscount)
        .where(SavedDiscount.business_id == business.id)
        .order_by(SavedDiscount.name, SavedDiscount.id)
    )
    data = RegisterData(
        register_id=register.id,
        register_name=register.name,
        branch_id=branch.id,
        branch_name=branch.name,
        currency=business.currency,
        timezone=business.timezone,
        date_format=business.date_format,
        time_format=business.time_format,
        receipt=receipt_shop(business, branch, rules.receipt),
        payments=rules.payments,
        tips_on=rules.payments.tips.enabled and await has_addon(session, business.id, TIPS),
        age_check=rules.age,
        approvals=ApprovalSettings.model_validate((row.approvals if row else None) or {}),
        drawer=DrawerSettings.model_validate((row.drawer if row else None) or {}),
        taxes=[
            TaxHere.model_validate(rate, from_attributes=True)
            for rate in await rates_at(session, business.id, branch.id)
        ],
        offers=await _offers(session, branch),
        categories=[CategoryPick.model_validate(c, from_attributes=True) for c in categories],
        modifier_groups=list((await picks(session, business.id)).values()),
        discounts=[SavedDiscountOut.model_validate(d, from_attributes=True) for d in discounts],
        people=await _people(session, branch),
        items=await _refs(
            await _rows(session, branch),
            await _links(session, business.id),
            await of_business(session, business.id),
        ),
    )
    now = _hash(data.model_dump(mode="json"))
    register.last_seen_at = datetime.now(UTC)
    await session.commit()
    return RegisterDataOut(
        version=now,
        server_time=datetime.now(UTC),
        receipt_prefix=prefix,
        next_receipt=await next_receipt(session, register.id, prefix),
        data=None if now == version else data,
    )


async def register_items(session: AsyncSession, token: str | None, ids: list[uuid.UUID]) -> ItemsOut:
    _, branch, _ = await _device(session, token)
    found = await _rows(session, branch, ids)
    links = await _links(session, branch.business_id, ids)
    packs = await of_variants(session, [row.variant_id for rows in found.values() for row in rows])
    pictures = {
        i: picture
        for i, picture in await session.execute(
            select(Product.id, Product.thumbnail).where(Product.id.in_(found))
        )
    }
    own = {
        i: picture
        for i, picture in await session.execute(
            select(Variant.id, Variant.thumbnail).where(
                Variant.product_id.in_(found), Variant.thumbnail.is_not(None)
            )
        )
    }
    return ItemsOut(
        items=[
            ItemHere(
                id=i,
                version=_version(rows, links.of(i), packs),
                name=rows[0].name,
                category_id=rows[0].category_id,
                option_names=rows[0].option_names or [],
                unit=rows[0].unit,
                allow_decimal=bool(rows[0].allow_decimal),
                age_restricted=rows[0].age_restricted,
                track_stock=rows[0].track_stock,
                tax_ids=rows[0].tax_ids,
                thumbnail=pictures.get(i),
                alternate_name=rows[0].alternate_name,
                color=rows[0].color,
                price_type=price_type(rows[0], rows[0].allow_decimal),
                show_on_pos=rows[0].show_on_pos,
                minimum_age=rows[0].minimum_age,
                more_category_ids=links.of(i)[1],
                modifier_group_ids=links.of(i)[0],
                variants=[
                    VariantHere(
                        id=row.variant_id,
                        name=variant_name(list(row.option_values or [])),
                        option_values=row.option_values or [],
                        sku=row.sku,
                        barcode=row.barcode,
                        price=row.price,
                        volume_ml=row.volume_ml,
                        available=row.available,
                        age_restricted=row.age_restricted or row.checked,
                        thumbnail=own.get(row.variant_id),
                        packs=packs.get(row.variant_id, []),
                    )
                    for row in rows
                ],
            )
            for i, rows in found.items()
        ]
    )
