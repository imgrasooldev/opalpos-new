"""Stock that goes back to a supplier, and the credit they owe for it.

draft -> sent -> credited. Sending takes the stock off the location (reason "supplier_return"). When the
supplier gives credit, it goes to their balance (`supplier_credits`), to use on a later order or to be paid
out. Cancelling a sent one puts the stock back.
"""

import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.business.models import Branch
from app.modules.inventory import items as docs
from app.modules.inventory.lots import LotPart
from app.modules.inventory.service import change_stock
from app.modules.purchasing import service as orders
from app.modules.purchasing.models import (
    PurchaseOrder,
    Supplier,
    SupplierCredit,
    SupplierReturn,
    SupplierReturnLine,
)
from app.modules.purchasing.schemas import (
    CreditIn,
    CreditOut,
    CreditPage,
    ReturnCredit,
    ReturnEdit,
    ReturnIn,
    ReturnLineIn,
    ReturnLineOut,
    ReturnOut,
    ReturnPage,
)
from app.modules.team.permissions import can

ZERO = Decimal(0)
CENT = Decimal("0.01")


def label(number: int) -> str:
    return f"SR-{number}"


async def _get(
    session: AsyncSession, user: User, return_id: uuid.UUID, *, lock: bool = False
) -> SupplierReturn:
    """`lock`: a second click waits for the first, so stock and credit never move twice."""
    row = await session.get(SupplierReturn, return_id, with_for_update=lock or None, populate_existing=lock)
    if row is None or row.business_id != user.business_id:
        raise AppError(404, "not_found", "Return not found.")
    return row


async def _lines(session: AsyncSession, return_id: uuid.UUID) -> list[SupplierReturnLine]:
    return list(
        await session.scalars(select(SupplierReturnLine).where(SupplierReturnLine.return_id == return_id))
    )


def _worth(lines: list[SupplierReturnLine]) -> Decimal:
    return sum((line.quantity * line.unit_cost for line in lines), ZERO).quantize(CENT, ROUND_HALF_UP)


async def _check_order(
    session: AsyncSession,
    row: SupplierReturn,
    found: dict[uuid.UUID, docs.Item],
    wanted: dict[uuid.UUID, Decimal],
) -> dict[uuid.UUID, Decimal]:
    """No more goes back than came in on the order. Returns what each of its items cost."""
    if row.order_id is None:
        return {}
    lines = {line.variant_id: line for line in await orders.order_lines(session, row.order_id)}
    earlier = await session.execute(
        select(SupplierReturnLine.variant_id, func.sum(SupplierReturnLine.quantity))
        .join(SupplierReturn, SupplierReturn.id == SupplierReturnLine.return_id)
        .where(
            SupplierReturn.order_id == row.order_id,
            SupplierReturn.id != row.id,
            SupplierReturn.status.in_(("sent", "credited")),
        )
        .group_by(SupplierReturnLine.variant_id)
    )
    gone = {variant_id: Decimal(quantity) for variant_id, quantity in earlier}
    for variant_id, quantity in wanted.items():
        name = found[variant_id].product_name
        line = lines.get(variant_id)
        if line is None:
            raise AppError(422, "not_on_order", f"{name} isn't on this purchase order.")
        left = Decimal(line.received_quantity or 0) - gone.get(variant_id, ZERO)
        if quantity > left:
            raise AppError(
                422,
                "more_than_received",
                f"{name}: at most {max(left, ZERO).normalize():f} can go back on this purchase order.",
            )
    return {v: orders.one_costs(line).quantize(CENT, ROUND_HALF_UP) for v, line in lines.items()}


async def _set_lines(
    session: AsyncSession, user: User, row: SupplierReturn, lines: list[ReturnLineIn]
) -> None:
    wanted = [(line.variant_id, line.quantity) for line in lines]
    found = await docs.stock_items(session, user.business_id, wanted)
    paid = await _check_order(session, row, found, dict(wanted))
    for old in await _lines(session, row.id):
        await session.delete(old)
    await session.flush()
    for line in lines:
        item = found[line.variant_id]
        cost = line.unit_cost if line.unit_cost is not None else paid.get(line.variant_id, item.cost)
        if cost is None:
            raise AppError(422, "cost_needed", f"Enter what {item.product_name} costs.")
        session.add(
            SupplierReturnLine(
                return_id=row.id,
                variant_id=line.variant_id,
                quantity=docs.q3(line.quantity),
                unit_cost=docs.q2(cost),
                reason=line.reason,
            )
        )
    await session.flush()


async def _out(session: AsyncSession, user: User, row: SupplierReturn, *, with_lines: bool) -> ReturnOut:
    supplier = await session.get(Supplier, row.supplier_id)
    branch = await session.get(Branch, row.branch_id)
    order = await session.get(PurchaseOrder, row.order_id) if row.order_id else None
    credit = await session.scalar(select(SupplierCredit).where(SupplierCredit.return_id == row.id))
    who = await docs.names(session, {row.created_by, row.sent_by})
    lines = await _lines(session, row.id)
    out_lines: list[ReturnLineOut] = []
    if with_lines:
        ids = {line.variant_id for line in lines}
        found = await docs.items(session, user.business_id, ids)
        stock = await docs.on_hand(session, row.branch_id, ids)
        out_lines = [
            ReturnLineOut(
                **found[line.variant_id].line(),
                quantity=line.quantity,
                unit_cost=line.unit_cost,
                line_total=_worth([line]),
                reason=line.reason,
                on_hand=stock.get(line.variant_id, ZERO),
            )
            for line in lines
            if line.variant_id in found
        ]
        out_lines.sort(key=lambda x: (x.product_name.lower(), x.variant_name.lower()))
    return ReturnOut(
        id=row.id,
        number=label(row.number),
        status=row.status,
        supplier_id=row.supplier_id,
        supplier_name=supplier.name if supplier else "",
        branch_id=row.branch_id,
        branch_name=branch.name if branch else "",
        order_id=row.order_id,
        order_number=orders.label(order.number) if order else None,
        reference=row.reference,
        note=row.note,
        units=sum((line.quantity for line in lines), ZERO),
        total=_worth(lines),
        credit=credit.amount if credit else None,
        created_at=row.created_at,
        created_by=who.get(row.created_by) if row.created_by else None,
        sent_at=row.sent_at,
        sent_by=who.get(row.sent_by) if row.sent_by else None,
        credited_at=credit.created_at if credit else None,
        lines=out_lines,
    )


async def create(session: AsyncSession, user: User, data: ReturnIn) -> ReturnOut:
    if data.send and not await can(session, user, "purchases.receive"):
        raise AppError(403, "forbidden", "You can write a return, but not take the stock off.")
    supplier_id, branch_id = data.supplier_id, data.branch_id
    if data.order_id:
        order = await orders.order_of(session, user, data.order_id)
        if supplier_id and supplier_id != order.supplier_id:
            raise AppError(422, "other_supplier", "This purchase order is from another supplier.")
        supplier_id, branch_id = order.supplier_id, branch_id or order.branch_id
    if supplier_id is None:
        raise AppError(422, "supplier_needed", "Pick the supplier it goes back to.")
    if branch_id is None:
        raise AppError(422, "location_needed", "Pick the location it leaves.")
    # Also one that is turned off: they can still owe credit for what goes back.
    supplier = await orders.supplier_of(session, user, supplier_id)
    branch = await docs.branch_of(session, user, branch_id)
    await docs.must_work_at(session, user, branch)
    row = SupplierReturn(
        business_id=user.business_id,
        number=await docs.next_number(session, SupplierReturn, user.business_id),
        supplier_id=supplier.id,
        branch_id=branch.id,
        order_id=data.order_id,
        reference=data.reference,
        note=data.note,
        created_by=user.id,
    )
    session.add(row)
    await session.flush()
    await _set_lines(session, user, row, data.lines)
    if data.send:
        return await send(session, user, row.id)
    await session.commit()
    return await _out(session, user, row, with_lines=True)


async def edit(session: AsyncSession, user: User, return_id: uuid.UUID, data: ReturnEdit) -> ReturnOut:
    row = await _get(session, user, return_id, lock=True)
    if row.status == "cancelled":
        raise AppError(409, "cancelled", "This return was cancelled.")
    for key in ("reference", "note"):
        if key in data.model_fields_set:
            setattr(row, key, getattr(data, key))
    if data.lines is not None:
        if row.status != "draft":
            raise AppError(409, "not_draft", "Items can change only while it's a draft.")
        await _set_lines(session, user, row, data.lines)
    await session.commit()
    return await _out(session, user, row, with_lines=True)


async def send(session: AsyncSession, user: User, return_id: uuid.UUID) -> ReturnOut:
    row = await _get(session, user, return_id, lock=True)
    if row.status != "draft":
        raise AppError(409, "not_draft", "This return was already sent or cancelled.")
    branch = await docs.branch_of(session, user, row.branch_id)
    await docs.must_work_at(session, user, branch)
    lines = await _lines(session, row.id)
    if not lines:
        raise AppError(422, "no_items", "Add at least one item.")
    wanted = {line.variant_id: line.quantity for line in lines}
    found = await docs.stock_items(session, user.business_id, list(wanted.items()))
    if row.order_id:
        # Two returns of one order can't both take the last ones.
        await session.get(PurchaseOrder, row.order_id, with_for_update=True)
    await _check_order(session, row, found, wanted)
    stock = await docs.on_hand(session, branch.id, set(wanted))
    short = [found[v].product_name for v, quantity in wanted.items() if stock.get(v, ZERO) < quantity]
    if short:
        raise AppError(
            409, "not_enough_stock", f"{branch.name} doesn't have enough of: {', '.join(short[:5])}."
        )
    supplier = await session.get(Supplier, row.supplier_id)
    note = f"{label(row.number)} to {supplier.name if supplier else 'the supplier'}"
    for line in lines:
        taken: list[LotPart] = []
        await change_stock(
            session,
            business_id=user.business_id,
            variant_id=line.variant_id,
            branch_id=branch.id,
            reason="supplier_return",
            change=-line.quantity,
            note=note,
            user_id=user.id,
            taken=taken,
        )
        line.lots = [part.as_json() for part in taken] or None
    row.status = "sent"
    row.sent_by = user.id
    row.sent_at = datetime.now(UTC)
    await session.commit()
    return await _out(session, user, row, with_lines=True)


async def cancel(session: AsyncSession, user: User, return_id: uuid.UUID) -> ReturnOut:
    row = await _get(session, user, return_id, lock=True)
    if row.status == "credited":
        raise AppError(409, "credited", "The supplier gave credit for it. Delete that entry first.")
    if row.status == "cancelled":
        raise AppError(409, "cancelled", "This return was already cancelled.")
    branch = await docs.branch_of(session, user, row.branch_id, open_only=False)
    await docs.must_work_at(session, user, branch)
    if row.status == "sent":
        for line in await _lines(session, row.id):
            await change_stock(
                session,
                business_id=user.business_id,
                variant_id=line.variant_id,
                branch_id=branch.id,
                reason="supplier_return",
                change=line.quantity,
                note=f"{label(row.number)} cancelled, stock back",
                user_id=user.id,
                lots_in=[LotPart.from_json(part) for part in line.lots or []],
            )
    row.status = "cancelled"
    await session.commit()
    return await _out(session, user, row, with_lines=True)


async def get(session: AsyncSession, user: User, return_id: uuid.UUID) -> ReturnOut:
    return await _out(session, user, await _get(session, user, return_id), with_lines=True)


async def listing(
    session: AsyncSession,
    user: User,
    *,
    supplier_id: uuid.UUID | None,
    branch_id: uuid.UUID | None,
    order_id: uuid.UUID | None,
    status: str | None,
    page: int,
    page_size: int,
) -> ReturnPage:
    query = select(SupplierReturn).where(SupplierReturn.business_id == user.business_id)
    for column, value in (
        (SupplierReturn.supplier_id, supplier_id),
        (SupplierReturn.branch_id, branch_id),
        (SupplierReturn.order_id, order_id),
        (SupplierReturn.status, status),
    ):
        if value:
            query = query.where(column == value)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        query.order_by(SupplierReturn.number.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    return ReturnPage(
        items=[await _out(session, user, row, with_lines=False) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


# ---------- the supplier's credit ----------


async def _balance(session: AsyncSession, supplier_id: uuid.UUID) -> Decimal:
    total = await session.scalar(
        select(func.sum(SupplierCredit.amount)).where(SupplierCredit.supplier_id == supplier_id)
    )
    return docs.q2(Decimal(total or 0))


async def _lock_supplier(session: AsyncSession, supplier_id: uuid.UUID) -> None:
    """One change of their credit at a time, so the same credit can't be used twice."""
    await session.get(Supplier, supplier_id, with_for_update=True)


async def _credits_out(session: AsyncSession, rows: list[SupplierCredit]) -> list[CreditOut]:
    who = await docs.names(session, {row.created_by for row in rows})
    sent = {row.return_id for row in rows if row.return_id}
    bought = {row.order_id for row in rows if row.order_id}
    numbers: dict[uuid.UUID, str] = {}
    for row_id, number in await session.execute(
        select(SupplierReturn.id, SupplierReturn.number).where(SupplierReturn.id.in_(sent))
    ):
        numbers[row_id] = label(number)
    for row_id, number in await session.execute(
        select(PurchaseOrder.id, PurchaseOrder.number).where(PurchaseOrder.id.in_(bought))
    ):
        numbers[row_id] = orders.label(number)
    return [
        CreditOut(
            id=row.id,
            kind=row.kind,
            amount=row.amount,
            return_id=row.return_id,
            return_number=numbers.get(row.return_id) if row.return_id else None,
            order_id=row.order_id,
            order_number=numbers.get(row.order_id) if row.order_id else None,
            reference=row.reference,
            note=row.note,
            created_at=row.created_at,
            created_by=who.get(row.created_by) if row.created_by else None,
        )
        for row in rows
    ]


async def give_credit(
    session: AsyncSession, user: User, return_id: uuid.UUID, data: ReturnCredit
) -> ReturnOut:
    row = await _get(session, user, return_id, lock=True)
    if row.status == "credited":
        raise AppError(409, "credited", "The supplier already gave credit for this return.")
    if row.status != "sent":
        raise AppError(409, "not_sent", "Send the return first.")
    worth = _worth(await _lines(session, row.id))
    amount = worth if data.amount is None else docs.q2(data.amount)
    if amount > worth:
        raise AppError(
            422,
            "too_much",
            f"That is more than the return is worth (${worth}). Add the rest as extra credit.",
        )
    session.add(
        SupplierCredit(
            business_id=user.business_id,
            supplier_id=row.supplier_id,
            kind="return",
            amount=amount,
            return_id=row.id,
            reference=data.reference,
            note=data.note,
            created_by=user.id,
        )
    )
    row.status = "credited"
    await session.commit()
    return await _out(session, user, row, with_lines=True)


async def add_credit(session: AsyncSession, user: User, supplier_id: uuid.UUID, data: CreditIn) -> CreditOut:
    supplier = await orders.supplier_of(session, user, supplier_id)
    if data.order_id and data.kind != "used":
        raise AppError(422, "no_order", "Only credit that is used goes with a purchase order.")
    await _lock_supplier(session, supplier.id)
    amount = docs.q2(data.amount)
    if data.kind != "added":
        balance = await _balance(session, supplier.id)
        if amount > balance:
            raise AppError(409, "not_enough_credit", f"{supplier.name} owes ${max(balance, ZERO)}.")
    if data.order_id:
        order = await orders.order_of(session, user, data.order_id)
        if order.supplier_id != supplier.id:
            raise AppError(422, "other_supplier", "This purchase order is from another supplier.")
        if order.status in ("draft", "cancelled"):
            raise AppError(409, "not_ordered", "Credit can be used on an order that was placed.")
        cost = orders.subtotal_of(await orders.order_lines(session, order.id)) + (order.shipping or ZERO)
        left = cost - await orders.credit_used(session, order.id)
        if amount > left:
            raise AppError(
                422, "more_than_order", f"Only ${docs.q2(left)} of {orders.label(order.number)} is left."
            )
    row = SupplierCredit(
        business_id=user.business_id,
        supplier_id=supplier.id,
        kind=data.kind,
        amount=amount if data.kind == "added" else -amount,
        order_id=data.order_id,
        reference=data.reference,
        note=data.note,
        created_by=user.id,
    )
    session.add(row)
    await session.commit()
    return (await _credits_out(session, [row]))[0]


async def delete_credit(session: AsyncSession, user: User, credit_id: uuid.UUID) -> None:
    row = await session.get(SupplierCredit, credit_id)
    if row is None or row.business_id != user.business_id:
        raise AppError(404, "not_found", "Credit entry not found.")
    await _lock_supplier(session, row.supplier_id)
    if row.amount > 0 and await _balance(session, row.supplier_id) < row.amount:
        raise AppError(409, "credit_used", "This credit was already used. Delete where it was used first.")
    if row.return_id:
        sent = await _get(session, user, row.return_id, lock=True)
        sent.status = "sent"
    await session.delete(row)
    await session.commit()


async def credits(
    session: AsyncSession, user: User, supplier_id: uuid.UUID, *, page: int, page_size: int
) -> CreditPage:
    supplier = await orders.supplier_of(session, user, supplier_id)
    query = select(SupplierCredit).where(SupplierCredit.supplier_id == supplier.id)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        query.order_by(SupplierCredit.created_at.desc(), SupplierCredit.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return CreditPage(
        balance=await _balance(session, supplier.id),
        items=await _credits_out(session, list(rows)),
        total=total,
        page=page,
        page_size=page_size,
    )
