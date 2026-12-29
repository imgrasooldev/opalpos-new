"""Modifier groups: choices added to an item when it is sold, such as extra coal for a hookah.

A group belongs to the shop and is put on as many items as needed. Each pick adds its price to the
item. A sale keeps its own copy of what was picked, so changing or deleting one never rewrites history.
"""

import uuid
from collections.abc import Collection

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.catalog.models import Modifier, ModifierGroup, Product, ProductModifierGroup
from app.modules.catalog.schemas import (
    GroupProductsIn,
    ModifierGroupIn,
    ModifierGroupOut,
    ModifierIn,
    ModifierOut,
    ModifierPick,
    ModifierRowIn,
)

MAX_GROUPS = 200
MAX_MODIFIERS = 100


def _modifier_out(row: Modifier) -> ModifierOut:
    return ModifierOut(
        id=row.id,
        name=row.name,
        alternate_name=row.alternate_name,
        price=row.price,
        available=row.available,
    )


async def picks(
    session: AsyncSession, business_id: uuid.UUID, ids: Collection[uuid.UUID] | None = None
) -> dict[uuid.UUID, ModifierPick]:
    """The shop's groups with their modifiers, in order; `ids` = only these."""
    some = [ModifierGroup.id.in_(ids)] if ids is not None else []
    groups = {
        g.id: ModifierPick(
            id=g.id,
            name=g.name,
            min_required=g.min_required,
            max_allowed=g.max_allowed,
            show_by_default=g.show_by_default,
            modifiers=[],
        )
        for g in await session.scalars(
            select(ModifierGroup)
            .where(ModifierGroup.business_id == business_id, *some)
            .order_by(ModifierGroup.sort_order, func.lower(ModifierGroup.name), ModifierGroup.id)
        )
    }
    for row in await session.scalars(
        select(Modifier).where(Modifier.group_id.in_(groups)).order_by(Modifier.sort_order, Modifier.id)
    ):
        groups[row.group_id].modifiers.append(_modifier_out(row))
    return groups


async def of_products(
    session: AsyncSession, business_id: uuid.UUID, product_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[ModifierPick]]:
    """The groups on each product, in the shop's order."""
    links: dict[uuid.UUID, set[uuid.UUID]] = {}
    for product_id, group_id in await session.execute(
        select(ProductModifierGroup.product_id, ProductModifierGroup.group_id).where(
            ProductModifierGroup.product_id.in_(product_ids)
        )
    ):
        links.setdefault(product_id, set()).add(group_id)
    if not links:
        return {}
    groups = await picks(session, business_id, set().union(*links.values()))
    return {p: [g for i, g in groups.items() if i in ids] for p, ids in links.items()}


async def _group(session: AsyncSession, user: User, group_id: uuid.UUID) -> ModifierGroup:
    row = await session.get(ModifierGroup, group_id)
    if row is None or row.business_id != user.business_id:
        raise AppError(404, "not_found", "Modifier group not found.")
    return row


async def _modifier(
    session: AsyncSession, user: User, group_id: uuid.UUID, modifier_id: uuid.UUID
) -> Modifier:
    await _group(session, user, group_id)
    row = await session.get(Modifier, modifier_id)
    if row is None or row.group_id != group_id:
        raise AppError(404, "not_found", "Modifier not found.")
    return row


async def _counts(session: AsyncSession, user: User) -> dict[uuid.UUID, int]:
    rows = await session.execute(
        select(ProductModifierGroup.group_id, func.count())
        .join(ModifierGroup, ModifierGroup.id == ProductModifierGroup.group_id)
        .where(ModifierGroup.business_id == user.business_id)
        .group_by(ProductModifierGroup.group_id)
    )
    return {group_id: count for group_id, count in rows}


async def list_groups(session: AsyncSession, user: User) -> list[ModifierGroupOut]:
    counts = await _counts(session, user)
    groups = await picks(session, user.business_id)
    return [ModifierGroupOut(**g.model_dump(), products=counts.get(i, 0)) for i, g in groups.items()]


async def get_group(session: AsyncSession, user: User, group_id: uuid.UUID) -> ModifierGroupOut:
    await _group(session, user, group_id)
    group = (await picks(session, user.business_id, [group_id]))[group_id]
    counts = await _counts(session, user)
    return ModifierGroupOut(**group.model_dump(), products=counts.get(group_id, 0))


async def save_group(
    session: AsyncSession, user: User, data: ModifierGroupIn, group_id: uuid.UUID | None = None
) -> ModifierGroupOut:
    row = await _group(session, user, group_id) if group_id else None
    mine = select(ModifierGroup.id).where(ModifierGroup.business_id == user.business_id)
    same = mine.where(func.lower(ModifierGroup.name) == data.name.lower())
    if group_id:
        same = same.where(ModifierGroup.id != group_id)
    if await session.scalar(same.limit(1)):
        raise AppError(409, "name_taken", f"A modifier group called {data.name} already exists.")
    if row is None:
        count = len(list(await session.scalars(mine)))
        if count >= MAX_GROUPS:
            raise AppError(409, "too_many", f"A shop can have up to {MAX_GROUPS} modifier groups.")
        row = ModifierGroup(business_id=user.business_id, sort_order=count)
        session.add(row)
    row.name = data.name
    row.min_required, row.max_allowed = data.min_required, data.max_allowed
    row.show_by_default = data.show_by_default
    await session.flush()
    if data.modifiers is not None:
        await _save_modifiers(session, row.id, data.modifiers)
    await session.commit()
    return await get_group(session, user, row.id)


async def _save_modifiers(session: AsyncSession, group_id: uuid.UUID, rows: list[ModifierRowIn]) -> None:
    current = {m.id: m for m in await session.scalars(select(Modifier).where(Modifier.group_id == group_id))}
    names = [r.name.lower() for r in rows]
    if len(set(names)) != len(names):
        raise AppError(422, "name_taken", "Each modifier can be listed once.")
    keep = {r.id for r in rows if r.id}
    if not keep <= set(current):
        raise AppError(404, "not_found", "Modifier not found.")
    for modifier_id, gone in current.items():
        if modifier_id not in keep:
            await session.delete(gone)
    for place, data in enumerate(rows):
        row = current.get(data.id) if data.id else None
        if row is None:
            row = Modifier(group_id=group_id)
            session.add(row)
        _fill(row, data)
        row.sort_order = place


def _fill(row: Modifier, data: ModifierIn) -> None:
    row.name, row.alternate_name = data.name, data.alternate_name or None
    row.price, row.available = data.price, data.available


async def save_modifier(
    session: AsyncSession,
    user: User,
    group_id: uuid.UUID,
    data: ModifierIn,
    modifier_id: uuid.UUID | None = None,
) -> ModifierOut:
    if modifier_id:
        row = await _modifier(session, user, group_id, modifier_id)
    else:
        await _group(session, user, group_id)
    others = [
        m
        for m in await session.scalars(select(Modifier).where(Modifier.group_id == group_id))
        if m.id != modifier_id
    ]
    if any(m.name.lower() == data.name.lower() for m in others):
        raise AppError(409, "name_taken", f"{data.name} is already in this group.")
    if not modifier_id:
        if len(others) >= MAX_MODIFIERS:
            raise AppError(409, "too_many", f"A group can have up to {MAX_MODIFIERS} modifiers.")
        row = Modifier(group_id=group_id, sort_order=max((m.sort_order for m in others), default=-1) + 1)
        session.add(row)
    _fill(row, data)
    await session.commit()
    await session.refresh(row)
    return _modifier_out(row)


async def delete_modifier(
    session: AsyncSession, user: User, group_id: uuid.UUID, modifier_id: uuid.UUID
) -> None:
    await session.delete(await _modifier(session, user, group_id, modifier_id))
    await session.commit()


async def delete_group(session: AsyncSession, user: User, group_id: uuid.UUID) -> None:
    row = await _group(session, user, group_id)
    # Done here too (not only by the database), so it's the same on every database.
    await session.execute(delete(ProductModifierGroup).where(ProductModifierGroup.group_id == row.id))
    await session.execute(delete(Modifier).where(Modifier.group_id == row.id))
    await session.delete(row)
    await session.commit()


async def set_products(
    session: AsyncSession, user: User, group_id: uuid.UUID, data: GroupProductsIn
) -> ModifierGroupOut:
    await _group(session, user, group_id)
    wanted = set(data.add) | set(data.remove)
    mine = set(
        await session.scalars(
            select(Product.id).where(Product.business_id == user.business_id, Product.id.in_(wanted))
        )
    )
    if mine != wanted:
        raise AppError(404, "not_found", "Item not found.")
    await session.execute(
        delete(ProductModifierGroup).where(
            ProductModifierGroup.group_id == group_id, ProductModifierGroup.product_id.in_(wanted)
        )
    )
    session.add_all(ProductModifierGroup(product_id=p, group_id=group_id) for p in set(data.add))
    await session.commit()
    return await get_group(session, user, group_id)


async def set_order(session: AsyncSession, user: User, ids: list[uuid.UUID]) -> list[ModifierGroupOut]:
    rows = {
        g.id: g
        for g in await session.scalars(
            select(ModifierGroup).where(ModifierGroup.business_id == user.business_id)
        )
    }
    if set(ids) != set(rows) or len(ids) != len(rows):
        raise AppError(422, "bad_order", "Send every modifier group once.")
    for place, group_id in enumerate(ids):
        rows[group_id].sort_order = place
    await session.commit()
    return await list_groups(session, user)
