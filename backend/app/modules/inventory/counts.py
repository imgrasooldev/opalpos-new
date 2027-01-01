"""Stock counts (cycle counts): pick items at a location, count them, review the differences, apply.

The system figure is compared when the count is applied, not when it starts, so sales made while
people were counting don't show up as a difference. Applying sets each counted item to its count.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.business.models import Branch
from app.modules.catalog import barcodes
from app.modules.catalog.models import Category, Product, Variant
from app.modules.inventory import items as docs
from app.modules.inventory.models import StockCount, StockCountLine
from app.modules.inventory.schemas import (
    CountFinish,
    CountIn,
    CountLineOut,
    CountOut,
    CountPage,
    CountSave,
    CountScan,
    CountScanned,
)
from app.modules.inventory.service import change_stock

ZERO = Decimal(0)
MAX_LINES = 5000
MOST = Decimal(10_000_000)  # of one item, as when it is typed


def label(number: int) -> str:
    return f"C-{number}"


async def _get(session: AsyncSession, user: User, count_id: uuid.UUID, *, lock: bool = False) -> StockCount:
    """`lock`: others changing this count wait, so two phones never lose each other's scans."""
    count = await session.get(StockCount, count_id, with_for_update=lock or None, populate_existing=lock)
    if count is None or count.business_id != user.business_id:
        raise AppError(404, "not_found", "Stock count not found.")
    return count


async def _lines(session: AsyncSession, count_id: uuid.UUID) -> list[StockCountLine]:
    return list(await session.scalars(select(StockCountLine).where(StockCountLine.count_id == count_id)))


async def _out(
    session: AsyncSession, user: User, count: StockCount, *, show_cost: bool, with_lines: bool
) -> CountOut:
    branch = await session.get(Branch, count.branch_id)
    who = await docs.names(session, {count.created_by, count.finished_by})
    lines = await _lines(session, count.id)
    ids = {line.variant_id for line in lines}
    found = await docs.items(session, user.business_id, ids)
    stock = await docs.on_hand(session, count.branch_id, ids) if count.status == "open" else {}
    out_lines: list[CountLineOut] = []
    units = ZERO
    value = ZERO
    for line in lines:
        item = found.get(line.variant_id)
        if item is None:
            continue
        system = line.expected if count.status != "open" else stock.get(line.variant_id, ZERO)
        system = system if system is not None else ZERO
        difference = None if line.counted is None else line.counted - system
        if difference is not None:
            units += difference
            value += difference * (item.cost or ZERO)
        out_lines.append(
            CountLineOut(
                **item.line(),
                counted=line.counted,
                on_hand=system,
                difference=difference,
                cost=item.cost if show_cost else None,
            )
        )
    out_lines.sort(key=lambda x: (x.product_name.lower(), x.variant_name.lower()))
    return CountOut(
        id=count.id,
        number=label(count.number),
        name=count.name,
        status=count.status,
        branch_id=count.branch_id,
        branch_name=branch.name if branch else "",
        note=count.note,
        items=len(lines),
        counted_items=sum(1 for line in lines if line.counted is not None),
        created_at=count.created_at,
        created_by=who.get(count.created_by) if count.created_by else None,
        finished_at=count.finished_at,
        finished_by=who.get(count.finished_by) if count.finished_by else None,
        units_difference=units if count.status != "cancelled" else None,
        value_difference=value.quantize(Decimal("0.01"))
        if show_cost and count.status != "cancelled"
        else None,
        lines=out_lines if with_lines else [],
    )


async def create(session: AsyncSession, user: User, data: CountIn, *, show_cost: bool) -> CountOut:
    branch = await docs.branch_of(session, user, data.branch_id)
    await docs.must_work_at(session, user, branch)
    picked: list[uuid.UUID] = []
    name = data.name
    tracked = (
        select(Variant.id)
        .join(Product, Product.id == Variant.product_id)
        .where(
            Variant.business_id == user.business_id, Variant.is_active, Product.is_active, Product.track_stock
        )
    )
    if data.full or data.category_id:
        query = tracked
        if data.category_id:
            category = await session.get(Category, data.category_id)
            if category is None or category.business_id != user.business_id:
                raise AppError(404, "not_found", "Category not found.")
            children = select(Category.id).where(Category.parent_id == category.id)
            query = query.where(or_(Product.category_id == category.id, Product.category_id.in_(children)))
            name = name or category.name
        else:
            name = name or "Full count"
        picked = list(await session.scalars(query.order_by(Product.name).limit(MAX_LINES + 1)))
        if len(picked) > MAX_LINES:
            raise AppError(
                422, "too_many_items", f"A count can have up to {MAX_LINES} items. Count by category."
            )
        if not picked:
            raise AppError(422, "no_items", "No items that track stock here.")
    elif data.variant_ids:
        await docs.stock_items(session, user.business_id, [(v, Decimal(1)) for v in data.variant_ids])
        picked = list(data.variant_ids)
    count = StockCount(
        business_id=user.business_id,
        number=await docs.next_number(session, StockCount, user.business_id),
        branch_id=branch.id,
        name=name or "Stock count",
        note=data.note,
        created_by=user.id,
    )
    session.add(count)
    await session.flush()
    for variant_id in picked:
        session.add(StockCountLine(count_id=count.id, variant_id=variant_id))
    await session.commit()
    return await _out(session, user, count, show_cost=show_cost, with_lines=True)


async def save(
    session: AsyncSession, user: User, count_id: uuid.UUID, data: CountSave, *, show_cost: bool
) -> CountOut:
    """Record counts. An item not on the count yet (scanned) is added to it."""
    count = await _get(session, user, count_id, lock=True)
    if count.status != "open":
        raise AppError(409, "count_closed", "This count is finished.")
    branch = await docs.branch_of(session, user, count.branch_id)
    await docs.must_work_at(session, user, branch)
    await docs.stock_items(
        session,
        user.business_id,
        [(line.variant_id, line.counted or ZERO) for line in data.lines],
        zero_ok=True,
    )
    existing = {line.variant_id: line for line in await _lines(session, count.id)}
    if len(existing) + len({line.variant_id for line in data.lines} - set(existing)) > MAX_LINES:
        raise AppError(422, "too_many_items", f"A count can have up to {MAX_LINES} items.")
    for line in data.lines:
        row = existing.get(line.variant_id)
        if row is None:
            session.add(
                StockCountLine(
                    count_id=count.id,
                    variant_id=line.variant_id,
                    counted=None if line.counted is None else docs.q3(line.counted),
                )
            )
        else:
            row.counted = None if line.counted is None else docs.q3(line.counted)
    count.updated_at = datetime.now(UTC)
    await session.commit()
    return await _out(session, user, count, show_cost=show_cost, with_lines=True)


async def scan(session: AsyncSession, user: User, count_id: uuid.UUID, data: CountScan) -> CountScanned:
    """One scan from a phone: only that item is answered, so it stays quick on a long count."""
    count = await _get(session, user, count_id, lock=True)
    if count.status != "open":
        raise AppError(409, "count_closed", "This count is finished.")
    branch = await docs.branch_of(session, user, count.branch_id)
    await docs.must_work_at(session, user, branch)
    variant_id, pack = data.variant_id, None
    if data.code:
        hit = await barcodes.find(session, user.business_id, data.code)
        if hit is None and variant_id is None:
            raise AppError(404, "unknown_barcode", "No item has this barcode.")
        if hit is None and variant_id is not None:
            await barcodes.learn(session, user, variant_id, data.code)
        elif hit is not None:
            if variant_id not in (None, hit.variant_id):
                raise AppError(409, "barcode_taken", "Another item already has this barcode.")
            variant_id, pack = hit.variant_id, hit
    assert variant_id is not None
    units = data.quantity * (pack.units if pack and not data.replace else 1)
    item = (await docs.stock_items(session, user.business_id, [(variant_id, units)], zero_ok=True))[
        variant_id
    ]
    if not item.active:
        raise AppError(409, "archived", f"{item.product_name} is archived. Make it active to count it.")
    line = await session.scalar(
        select(StockCountLine).where(
            StockCountLine.count_id == count.id, StockCountLine.variant_id == variant_id
        )
    )
    if line is None:
        if len(await _lines(session, count.id)) >= MAX_LINES:
            raise AppError(422, "too_many_items", f"A count can have up to {MAX_LINES} items.")
        line = StockCountLine(count_id=count.id, variant_id=variant_id)
        session.add(line)
    before = line.counted or ZERO
    total = docs.q3(units if data.replace else before + units)
    if total > MOST:
        raise AppError(422, "too_many", "That is more than one item can have.")
    line.counted = total
    count.updated_at = datetime.now(UTC)
    await session.commit()
    items, counted = (
        await session.execute(
            select(func.count(), func.count(StockCountLine.counted)).where(
                StockCountLine.count_id == count.id
            )
        )
    ).one()
    return CountScanned(
        **(item.line() | {"barcode": item.barcode or data.code}),
        counted=total,
        added=total - before,
        pack_name=pack.name if pack and pack.units > 1 else None,
        pack_units=pack.units if pack and pack.units > 1 else None,
        decimals=item.decimals,
        items=items,
        counted_items=counted,
    )


async def finish(
    session: AsyncSession, user: User, count_id: uuid.UUID, data: CountFinish, *, show_cost: bool
) -> CountOut:
    count = await _get(session, user, count_id, lock=True)
    if count.status != "open":
        raise AppError(409, "count_closed", "This count is finished.")
    branch = await docs.branch_of(session, user, count.branch_id)
    await docs.must_work_at(session, user, branch)
    lines = await _lines(session, count.id)
    if not any(line.counted is not None for line in lines) and not data.zero_uncounted:
        raise AppError(422, "nothing_counted", "Count at least one item first.")
    stock = await docs.on_hand(session, branch.id, {line.variant_id for line in lines})
    note = f"Stock count {label(count.number)}"
    for line in lines:
        line.expected = docs.q3(stock.get(line.variant_id, ZERO))
        if line.counted is None:
            if not data.zero_uncounted:
                continue
            line.counted = docs.q3(ZERO)
        if line.counted != line.expected:
            await change_stock(
                session,
                business_id=user.business_id,
                variant_id=line.variant_id,
                branch_id=branch.id,
                reason="count",
                set_to=line.counted,
                note=note,
                user_id=user.id,
            )
    count.status = "done"
    count.finished_by = user.id
    count.finished_at = datetime.now(UTC)
    await session.commit()
    return await _out(session, user, count, show_cost=show_cost, with_lines=True)


async def cancel(session: AsyncSession, user: User, count_id: uuid.UUID, *, show_cost: bool) -> CountOut:
    count = await _get(session, user, count_id, lock=True)
    if count.status != "open":
        raise AppError(409, "count_closed", "This count is finished.")
    count.status = "cancelled"
    count.finished_by = user.id
    count.finished_at = datetime.now(UTC)
    await session.commit()
    return await _out(session, user, count, show_cost=show_cost, with_lines=False)


async def get(session: AsyncSession, user: User, count_id: uuid.UUID, *, show_cost: bool) -> CountOut:
    return await _out(
        session, user, await _get(session, user, count_id), show_cost=show_cost, with_lines=True
    )


async def listing(
    session: AsyncSession,
    user: User,
    *,
    branch_id: uuid.UUID | None,
    status: str | None,
    show_cost: bool,
    page: int,
    page_size: int,
) -> CountPage:
    query = select(StockCount).where(StockCount.business_id == user.business_id)
    if branch_id:
        query = query.where(StockCount.branch_id == branch_id)
    if status:
        query = query.where(StockCount.status == status)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        query.order_by(StockCount.number.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    return CountPage(
        items=[await _out(session, user, c, show_cost=show_cost, with_lines=False) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
