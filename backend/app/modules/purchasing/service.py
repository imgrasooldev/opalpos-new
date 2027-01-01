"""Suppliers and purchase orders.

draft -> ordered -> partial -> received. Receiving adds the stock at the delivery location (reason
"purchase") and, by default, moves each item's cost to the weighted average of what was on hand and
what arrived. A partly received order can be closed when the rest won't come.
"""

import uuid
from datetime import UTC, datetime
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.business.models import Branch
from app.modules.catalog.models import Product, ProductBranch, Variant
from app.modules.catalog.packs import of_variants
from app.modules.inventory import items as docs
from app.modules.inventory.lots import LotPart
from app.modules.inventory.models import StockLevel, StockTransfer, StockTransferLine
from app.modules.inventory.service import change_stock, new_cost
from app.modules.purchasing.models import (
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
    SupplierCredit,
    SupplierReturn,
    SupplierReturnLine,
)
from app.modules.purchasing.schemas import (
    OrderEdit,
    OrderIn,
    OrderLineIn,
    OrderLineOut,
    OrderOut,
    OrderPack,
    OrderPage,
    OrderReceive,
    ReorderRequest,
    ReorderResult,
    Suggestion,
    SupplierEdit,
    SupplierIn,
    SupplierOut,
)

ZERO = Decimal(0)
CENT = Decimal("0.01")
OPEN = ("ordered", "partial")


def label(number: int) -> str:
    return f"PO-{number}"


# ---------- suppliers ----------


async def supplier_of(session: AsyncSession, user: User, supplier_id: uuid.UUID) -> Supplier:
    supplier = await session.get(Supplier, supplier_id)
    if supplier is None or supplier.business_id != user.business_id:
        raise AppError(404, "not_found", "Supplier not found.")
    return supplier


async def _suppliers_out(session: AsyncSession, suppliers: list[Supplier]) -> list[SupplierOut]:
    ids = [s.id for s in suppliers]
    if not ids:
        return []
    open_orders = (
        select(PurchaseOrder.supplier_id, func.count())
        .where(PurchaseOrder.supplier_id.in_(ids), PurchaseOrder.status.in_(OPEN))
        .group_by(PurchaseOrder.supplier_id)
    )
    credit = (
        select(SupplierCredit.supplier_id, func.sum(SupplierCredit.amount))
        .where(SupplierCredit.supplier_id.in_(ids))
        .group_by(SupplierCredit.supplier_id)
    )
    waiting = (
        select(
            SupplierReturn.supplier_id, func.sum(SupplierReturnLine.quantity * SupplierReturnLine.unit_cost)
        )
        .join(SupplierReturnLine, SupplierReturnLine.return_id == SupplierReturn.id)
        .where(SupplierReturn.supplier_id.in_(ids), SupplierReturn.status == "sent")
        .group_by(SupplierReturn.supplier_id)
    )
    counts: dict[uuid.UUID, int] = {row[0]: row[1] for row in await session.execute(open_orders)}
    credits, owed = [
        {row[0]: Decimal(row[1] or 0).quantize(CENT, ROUND_HALF_UP) for row in await session.execute(query)}
        for query in (credit, waiting)
    ]
    return [
        SupplierOut(
            id=supplier.id,
            name=supplier.name,
            contact_name=supplier.contact_name,
            phone=supplier.phone,
            email=supplier.email,
            address=supplier.address,
            account_number=supplier.account_number,
            notes=supplier.notes,
            is_active=supplier.is_active,
            open_orders=counts.get(supplier.id, 0),
            credit=credits.get(supplier.id, docs.q2(ZERO)),
            waiting_credit=owed.get(supplier.id, docs.q2(ZERO)),
        )
        for supplier in suppliers
    ]


async def _supplier_out(session: AsyncSession, supplier: Supplier) -> SupplierOut:
    return (await _suppliers_out(session, [supplier]))[0]


async def _name_taken(session: AsyncSession, user: User, name: str, but: uuid.UUID | None = None) -> None:
    query = select(Supplier.id).where(
        Supplier.business_id == user.business_id, func.lower(Supplier.name) == name.lower()
    )
    if but:
        query = query.where(Supplier.id != but)
    if await session.scalar(query):
        raise AppError(409, "name_taken", "There's already a supplier with this name.")


async def suppliers(session: AsyncSession, user: User, *, include_inactive: bool) -> list[SupplierOut]:
    query = select(Supplier).where(Supplier.business_id == user.business_id)
    if not include_inactive:
        query = query.where(Supplier.is_active)
    rows = await session.scalars(query.order_by(func.lower(Supplier.name)))
    return await _suppliers_out(session, list(rows))


async def add_supplier(session: AsyncSession, user: User, data: SupplierIn) -> SupplierOut:
    await _name_taken(session, user, data.name)
    supplier = Supplier(business_id=user.business_id, **data.model_dump())
    session.add(supplier)
    await session.commit()
    return await _supplier_out(session, supplier)


async def edit_supplier(
    session: AsyncSession, user: User, supplier_id: uuid.UUID, data: SupplierEdit
) -> SupplierOut:
    supplier = await supplier_of(session, user, supplier_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("name") is None:
        changes.pop("name", None)
    else:
        await _name_taken(session, user, changes["name"], supplier.id)
    if changes.get("is_active") is None:
        changes.pop("is_active", None)
    for key, value in changes.items():
        setattr(supplier, key, value)
    await session.commit()
    return await _supplier_out(session, supplier)


# ---------- purchase orders ----------


async def order_of(session: AsyncSession, user: User, order_id: uuid.UUID) -> PurchaseOrder:
    order = await session.get(PurchaseOrder, order_id)
    if order is None or order.business_id != user.business_id:
        raise AppError(404, "not_found", "Purchase order not found.")
    return order


async def order_lines(session: AsyncSession, order_id: uuid.UUID) -> list[PurchaseOrderLine]:
    return list(
        await session.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.order_id == order_id))
    )


def _total(line: PurchaseOrderLine) -> Decimal:
    if line.pack_units and line.pack_cost is not None:
        return line.pack_cost * line.quantity / line.pack_units
    return line.quantity * line.unit_cost


def one_costs(line: PurchaseOrderLine) -> Decimal:
    """Not rounded for a pack, so the item's average cost isn't off."""
    if line.pack_units and line.pack_cost is not None:
        return line.pack_cost / line.pack_units
    return line.unit_cost


def subtotal_of(lines: list[PurchaseOrderLine]) -> Decimal:
    return sum((_total(line) for line in lines), ZERO).quantize(CENT, ROUND_HALF_UP)


async def credit_used(session: AsyncSession, order_id: uuid.UUID) -> Decimal:
    """Supplier credit used on this order."""
    used = await session.scalar(
        select(func.sum(SupplierCredit.amount)).where(
            SupplierCredit.order_id == order_id, SupplierCredit.kind == "used"
        )
    )
    return docs.q2(-Decimal(used or 0))


def _pack_cost(line: PurchaseOrderLine, cost: Decimal) -> None:
    assert line.pack_units
    line.pack_cost = docs.q2(cost)
    line.unit_cost = (cost / line.pack_units).quantize(CENT, ROUND_HALF_UP)


def _new_line(order: PurchaseOrder, data: OrderLineIn, name: str) -> PurchaseOrderLine:
    line = PurchaseOrderLine(order_id=order.id, variant_id=data.variant_id, quantity=docs.q3(data.quantity))
    if data.pack:
        if data.quantity % data.pack.units:
            raise AppError(
                422,
                "whole_packs",
                f"{name}: {data.quantity.normalize():f} isn't whole packs of {data.pack.units}.",
            )
        line.pack_name, line.pack_units = data.pack.name, data.pack.units
        _pack_cost(line, data.pack.cost)
    elif data.unit_cost is None:
        raise AppError(422, "cost_needed", f"Enter what {name} costs.")
    else:
        line.unit_cost = docs.q2(data.unit_cost)
    return line


async def _set_lines(
    session: AsyncSession, user: User, order: PurchaseOrder, lines: list[OrderLineIn]
) -> None:
    found = await docs.stock_items(
        session, user.business_id, [(line.variant_id, line.quantity) for line in lines]
    )
    for old in await order_lines(session, order.id):
        await session.delete(old)
    await session.flush()
    for line in lines:
        session.add(_new_line(order, line, found[line.variant_id].product_name))


async def _out(session: AsyncSession, user: User, order: PurchaseOrder, *, with_lines: bool) -> OrderOut:
    supplier = await session.get(Supplier, order.supplier_id)
    branch = await session.get(Branch, order.branch_id)
    who = await docs.names(session, {order.created_by})
    lines = await order_lines(session, order.id)
    subtotal = subtotal_of(lines)
    out_lines: list[OrderLineOut] = []
    if with_lines:
        ids = {line.variant_id for line in lines}
        found = await docs.items(session, user.business_id, ids)
        stock = await docs.on_hand(session, order.branch_id, ids)
        packs = await of_variants(session, ids)
        codes: dict[uuid.UUID, str | None] = {}
        if ids:
            rows = await session.execute(select(Variant.id, Variant.supplier_code).where(Variant.id.in_(ids)))
            codes = {variant_id: code for variant_id, code in rows}
        for line in lines:
            item = found.get(line.variant_id)
            if item is None:
                continue
            out_lines.append(
                OrderLineOut(
                    **item.line(),
                    quantity=line.quantity,
                    unit_cost=line.unit_cost,
                    received_quantity=line.received_quantity or ZERO,
                    line_total=_total(line).quantize(CENT, ROUND_HALF_UP),
                    on_hand=stock.get(line.variant_id, ZERO),
                    supplier_code=codes.get(line.variant_id),
                    pack=OrderPack(name=line.pack_name or "Pack", units=line.pack_units, cost=line.pack_cost)
                    if line.pack_units and line.pack_cost is not None
                    else None,
                    packs=packs.get(line.variant_id, []),
                )
            )
        out_lines.sort(key=lambda x: (x.product_name.lower(), x.variant_name.lower()))
    return OrderOut(
        id=order.id,
        number=label(order.number),
        status=order.status,
        supplier_id=order.supplier_id,
        supplier_name=supplier.name if supplier else "",
        branch_id=order.branch_id,
        branch_name=branch.name if branch else "",
        expected_on=order.expected_on,
        reference=order.reference,
        note=order.note,
        shipping=order.shipping,
        subtotal=subtotal,
        total=subtotal + (order.shipping or ZERO),
        credit_used=await credit_used(session, order.id),
        units=sum((line.quantity for line in lines), ZERO),
        received_units=sum((line.received_quantity or ZERO for line in lines), ZERO),
        created_at=order.created_at,
        created_by=who.get(order.created_by) if order.created_by else None,
        ordered_at=order.ordered_at,
        received_at=order.received_at,
        lines=out_lines,
    )


async def create_order(session: AsyncSession, user: User, data: OrderIn) -> OrderOut:
    supplier = await supplier_of(session, user, data.supplier_id)
    if not supplier.is_active:
        raise AppError(409, "supplier_inactive", f"{supplier.name} is turned off.")
    branch = await docs.branch_of(session, user, data.branch_id)
    await docs.must_work_at(session, user, branch)
    order = PurchaseOrder(
        business_id=user.business_id,
        number=await docs.next_number(session, PurchaseOrder, user.business_id),
        supplier_id=supplier.id,
        branch_id=branch.id,
        expected_on=data.expected_on,
        reference=data.reference,
        note=data.note,
        shipping=docs.q2(data.shipping),
        created_by=user.id,
    )
    session.add(order)
    await session.flush()
    await _set_lines(session, user, order, data.lines)
    await session.commit()
    return await _out(session, user, order, with_lines=True)


async def edit_order(session: AsyncSession, user: User, order_id: uuid.UUID, data: OrderEdit) -> OrderOut:
    order = await order_of(session, user, order_id)
    if order.status in ("received", "closed", "cancelled"):
        raise AppError(409, "order_closed", "This order is finished.")
    fields = data.model_fields_set
    draft_only = {"supplier_id", "branch_id", "lines"} & {f for f in fields if getattr(data, f) is not None}
    if draft_only and order.status != "draft":
        raise AppError(409, "not_draft", "Items, supplier and location can change only while it's a draft.")
    if data.supplier_id:
        supplier = await supplier_of(session, user, data.supplier_id)
        order.supplier_id = supplier.id
    if data.branch_id:
        branch = await docs.branch_of(session, user, data.branch_id)
        await docs.must_work_at(session, user, branch)
        order.branch_id = branch.id
    for key in ("expected_on", "reference", "note"):
        if key in fields:
            setattr(order, key, getattr(data, key))
    if data.shipping is not None:
        order.shipping = docs.q2(data.shipping)
    if data.lines is not None:
        await _set_lines(session, user, order, data.lines)
    await session.commit()
    return await _out(session, user, order, with_lines=True)


async def mark_ordered(session: AsyncSession, user: User, order_id: uuid.UUID) -> OrderOut:
    order = await order_of(session, user, order_id)
    if order.status != "draft":
        raise AppError(409, "not_draft", "This order was already placed.")
    if not await order_lines(session, order.id):
        raise AppError(422, "no_items", "Add at least one item.")
    order.status = "ordered"
    order.ordered_at = datetime.now(UTC)
    await session.commit()
    return await _out(session, user, order, with_lines=True)


async def _learn_supplier(session: AsyncSession, variant_id: uuid.UUID, supplier_id: uuid.UUID) -> None:
    """An item with no supplier yet gets the one it was just bought from."""
    product = await session.scalar(
        select(Product).join(Variant, Variant.product_id == Product.id).where(Variant.id == variant_id)
    )
    if product is not None and product.supplier_id is None:
        product.supplier_id = supplier_id


async def receive(session: AsyncSession, user: User, order_id: uuid.UUID, data: OrderReceive) -> OrderOut:
    order = await order_of(session, user, order_id)
    if order.status not in ("draft", "ordered", "partial"):
        raise AppError(409, "order_closed", "This order is finished.")
    branch = await docs.branch_of(session, user, order.branch_id)
    await docs.must_work_at(session, user, branch)
    lines = {line.variant_id: line for line in await order_lines(session, order.id)}
    if not lines:
        raise AppError(422, "no_items", "Add at least one item.")
    now: dict[uuid.UUID, tuple[Decimal, Decimal | None]]
    expiry: dict[uuid.UUID, LotPart] = {}
    if data.lines is None:
        now = {
            v: (max(line.quantity - (line.received_quantity or ZERO), ZERO), None)
            for v, line in lines.items()
        }
    else:
        if len({line.variant_id for line in data.lines}) != len(data.lines):
            raise AppError(422, "duplicate_item", "An item is listed twice.")
        if not {line.variant_id for line in data.lines} <= set(lines):
            raise AppError(422, "not_on_order", "An item isn't on this order.")
        now = {line.variant_id: (line.received, line.unit_cost) for line in data.lines}
        expiry = {
            line.variant_id: LotPart(line.expires_on, line.lot_code, line.received)
            for line in data.lines
            if line.expires_on
        }
    if not any(quantity > 0 for quantity, _ in now.values()):
        raise AppError(422, "nothing_received", "Enter how many arrived.")
    found = await docs.items(session, user.business_id, set(now))
    for variant_id, (quantity, _) in now.items():
        item = found.get(variant_id)
        if item and not item.decimals and quantity != quantity.to_integral_value():
            raise AppError(422, "whole_numbers", f"{item.product_name} is counted in whole numbers.")
    pack_costs = {x.variant_id: x.pack_cost for x in data.lines or [] if x.pack_cost is not None}
    note = label(order.number)
    for variant_id, (quantity, cost) in now.items():
        if quantity <= 0:
            continue
        line = lines[variant_id]
        if line.pack_units and pack_costs.get(variant_id) is not None:
            _pack_cost(line, pack_costs[variant_id])
        elif cost is not None and docs.q2(cost) != line.unit_cost:
            line.unit_cost = docs.q2(cost)
            line.pack_cost = docs.q2(cost * line.pack_units) if line.pack_units else None
        if data.update_cost:
            await new_cost(session, variant_id, quantity, one_costs(line))
        await change_stock(
            session,
            business_id=user.business_id,
            variant_id=variant_id,
            branch_id=branch.id,
            reason="purchase",
            change=quantity,
            note=note,
            user_id=user.id,
            lots_in=[expiry[variant_id]] if variant_id in expiry else None,
        )
        await _learn_supplier(session, variant_id, order.supplier_id)
        line.received_quantity = docs.q3((line.received_quantity or ZERO) + quantity)
    if order.ordered_at is None:
        order.ordered_at = datetime.now(UTC)
    done = all((line.received_quantity or ZERO) >= line.quantity for line in lines.values())
    order.status = "received" if done else "partial"
    if done:
        order.received_at = datetime.now(UTC)
    await session.commit()
    return await _out(session, user, order, with_lines=True)


async def close(session: AsyncSession, user: User, order_id: uuid.UUID) -> OrderOut:
    """The rest of a partly received order won't come."""
    order = await order_of(session, user, order_id)
    if order.status != "partial":
        raise AppError(409, "not_partial", "Only a partly received order can be closed.")
    order.status = "closed"
    order.received_at = datetime.now(UTC)
    await session.commit()
    return await _out(session, user, order, with_lines=True)


async def cancel(session: AsyncSession, user: User, order_id: uuid.UUID) -> OrderOut:
    order = await order_of(session, user, order_id)
    if order.status not in ("draft", "ordered"):
        raise AppError(409, "cant_cancel", "Stock was already received on this order. Close it instead.")
    if await credit_used(session, order.id):
        raise AppError(409, "credit_used", "Supplier credit was used on this order. Delete that entry first.")
    order.status = "cancelled"
    await session.commit()
    return await _out(session, user, order, with_lines=True)


async def get_order(session: AsyncSession, user: User, order_id: uuid.UUID) -> OrderOut:
    return await _out(session, user, await order_of(session, user, order_id), with_lines=True)


async def orders(
    session: AsyncSession,
    user: User,
    *,
    supplier_id: uuid.UUID | None,
    branch_id: uuid.UUID | None,
    status: str | None,
    page: int,
    page_size: int,
) -> OrderPage:
    query = select(PurchaseOrder).where(PurchaseOrder.business_id == user.business_id)
    if supplier_id:
        query = query.where(PurchaseOrder.supplier_id == supplier_id)
    if branch_id:
        query = query.where(PurchaseOrder.branch_id == branch_id)
    if status == "open":
        query = query.where(PurchaseOrder.status.in_(("draft", *OPEN)))
    elif status:
        query = query.where(PurchaseOrder.status == status)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        query.order_by(PurchaseOrder.number.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    return OrderPage(
        items=[await _out(session, user, o, with_lines=False) for o in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


async def incoming(
    session: AsyncSession,
    business_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    ids: set[uuid.UUID] | None = None,
    *,
    with_drafts: bool = False,
) -> dict[uuid.UUID, Decimal]:
    """Stock on its way to a location (or to any): still to come on placed purchase orders, plus
    transfers in transit. Drafts don't count here: nothing was ordered yet."""
    out: dict[uuid.UUID, Decimal] = {}
    statuses = ("draft", *OPEN) if with_drafts else OPEN
    orders = (
        select(
            PurchaseOrderLine.variant_id,
            func.sum(PurchaseOrderLine.quantity - PurchaseOrderLine.received_quantity),
        )
        .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderLine.order_id)
        .where(PurchaseOrder.business_id == business_id, PurchaseOrder.status.in_(statuses))
        .group_by(PurchaseOrderLine.variant_id)
    )
    moving = (
        select(StockTransferLine.variant_id, func.sum(StockTransferLine.quantity))
        .join(StockTransfer, StockTransfer.id == StockTransferLine.transfer_id)
        .where(StockTransfer.business_id == business_id, StockTransfer.status == "in_transit")
        .group_by(StockTransferLine.variant_id)
    )
    if branch_id is not None:
        orders = orders.where(PurchaseOrder.branch_id == branch_id)
        moving = moving.where(StockTransfer.to_branch_id == branch_id)
    if ids is not None:
        orders = orders.where(PurchaseOrderLine.variant_id.in_(ids))
        moving = moving.where(StockTransferLine.variant_id.in_(ids))
    for query in (orders, moving):
        for variant_id, waiting in await session.execute(query):
            amount = max(Decimal(waiting or 0), ZERO)
            if amount:
                out[variant_id] = out.get(variant_id, ZERO) + amount
    return out


async def suggest(
    session: AsyncSession,
    user: User,
    branch_id: uuid.UUID,
    supplier_id: uuid.UUID | None = None,
    out_of_stock: bool = False,
) -> list[Suggestion]:
    """Items at or below their reorder point here, with how many to order (up to the restock level).

    With a supplier: only its items and items with no supplier set. With out_of_stock: after those, items
    sold here that have none left but no reorder point, one of each (up to their restock level if set).
    """
    branch = await docs.branch_of(session, user, branch_id)
    level = select(StockLevel).where(StockLevel.branch_id == branch.id).subquery()
    only = [or_(Product.supplier_id == supplier_id, Product.supplier_id.is_(None))] if supplier_id else []
    point_here = func.coalesce(level.c.reorder_point, Variant.reorder_point)
    left = func.coalesce(level.c.quantity, 0)
    wanted: ColumnElement[bool] = left <= point_here
    if out_of_stock:
        here = select(ProductBranch.product_id).where(ProductBranch.branch_id == branch.id)
        gone = and_(point_here.is_(None), left <= 0, or_(Product.all_locations, Product.id.in_(here)))
        wanted = or_(wanted, gone)
    rows = (
        await session.execute(
            select(
                Variant.id,
                left,
                point_here,
                level.c.restock_to,
                Variant.cost,
                Product.supplier_id,
                Variant.supplier_code,
            )
            .join(Product, Product.id == Variant.product_id)
            .outerjoin(level, level.c.variant_id == Variant.id)
            .where(
                Variant.business_id == user.business_id,
                Variant.is_active,
                Product.is_active,
                Product.track_stock,
                wanted,
                *only,
            )
            .order_by(point_here.is_(None), func.lower(Product.name), Variant.id)
            .limit(1000)
        )
    ).all()
    ids = {row[0] for row in rows}
    # Drafts count here too, so the same items aren't suggested twice.
    on_order = await incoming(session, user.business_id, branch.id, ids, with_drafts=True) if ids else {}
    found = await docs.items(session, user.business_id, ids)
    packs = await of_variants(session, ids)
    out: list[Suggestion] = []
    for variant_id, quantity, point, restock, cost, supplier, code in rows:
        item = found.get(variant_id)
        if item is None:
            continue
        have = Decimal(quantity or 0)
        point = None if point is None else Decimal(point)
        target = Decimal(restock) if restock is not None else max((point or ZERO) * 2, Decimal(1))
        waiting = on_order.get(variant_id, ZERO)
        need = target - have - waiting
        if not item.decimals:
            need = need.to_integral_value(rounding=ROUND_CEILING)
        if need <= 0:
            continue
        out.append(
            Suggestion(
                **item.line(),
                on_hand=have,
                reorder_point=point,
                restock_to=restock,
                suggested=docs.q3(need),
                unit_cost=cost,
                on_order=waiting,
                supplier_id=supplier,
                supplier_code=code,
                packs=packs.get(variant_id, []),
            )
        )
    out.sort(key=lambda x: (x.reorder_point is None, x.product_name.lower(), x.variant_name.lower()))
    return out


async def reorder(session: AsyncSession, user: User, data: ReorderRequest) -> ReorderResult:
    """One draft purchase order per supplier for everything low at a location."""
    branch = await docs.branch_of(session, user, data.branch_id)
    await docs.must_work_at(session, user, branch)
    picked = set(data.supplier_ids or [])
    groups: dict[uuid.UUID, list[Suggestion]] = {}
    without = 0
    for item in await suggest(session, user, branch.id):
        if item.supplier_id is None:
            without += 1
        elif not picked or item.supplier_id in picked:
            groups.setdefault(item.supplier_id, []).append(item)
    made: list[OrderOut] = []
    for supplier_id, wanted in groups.items():
        supplier = await session.get(Supplier, supplier_id)
        if supplier is None or not supplier.is_active:
            without += len(wanted)
            continue
        made.append(
            await create_order(
                session,
                user,
                OrderIn(
                    supplier_id=supplier_id,
                    branch_id=branch.id,
                    lines=[
                        OrderLineIn(
                            variant_id=w.variant_id, quantity=w.suggested, unit_cost=w.unit_cost or ZERO
                        )
                        for w in wanted
                    ],
                ),
            )
        )
    made.sort(key=lambda o: o.supplier_name.lower())
    return ReorderResult(orders=made, without_supplier=without)
