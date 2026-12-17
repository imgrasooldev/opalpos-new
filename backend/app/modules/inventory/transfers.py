"""Stock transfers between locations: draft -> send (leaves the sender, in transit) -> receive.

Sending takes the stock off the sender at once (it is on the truck, not on their shelf). Receiving
adds what actually arrived; a short delivery stays on the transfer as received < sent.
Cancelling a transfer in transit puts the stock back at the sender.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.business.models import Branch
from app.modules.inventory import items as docs
from app.modules.inventory.lots import LotPart, first_part
from app.modules.inventory.models import StockTransfer, StockTransferLine
from app.modules.inventory.schemas import (
    TransferEdit,
    TransferIn,
    TransferLineIn,
    TransferLineOut,
    TransferOut,
    TransferPage,
    TransferReceive,
)
from app.modules.inventory.service import change_stock

ZERO = Decimal(0)


def label(number: int) -> str:
    return f"T-{number}"


def _parts(line: StockTransferLine) -> list[LotPart]:
    """The expiry batches that left the sender with this line."""
    return [LotPart.from_json(part) for part in line.lots or []]


async def _get(session: AsyncSession, user: User, transfer_id: uuid.UUID) -> StockTransfer:
    transfer = await session.get(StockTransfer, transfer_id)
    if transfer is None or transfer.business_id != user.business_id:
        raise AppError(404, "not_found", "Transfer not found.")
    return transfer


async def _lines(session: AsyncSession, transfer_id: uuid.UUID) -> list[StockTransferLine]:
    return list(
        await session.scalars(select(StockTransferLine).where(StockTransferLine.transfer_id == transfer_id))
    )


async def _set_lines(
    session: AsyncSession, user: User, transfer: StockTransfer, lines: list[TransferLineIn]
) -> None:
    await docs.stock_items(session, user.business_id, [(line.variant_id, line.quantity) for line in lines])
    for old in await _lines(session, transfer.id):
        await session.delete(old)
    await session.flush()
    for line in lines:
        session.add(
            StockTransferLine(
                transfer_id=transfer.id, variant_id=line.variant_id, quantity=docs.q3(line.quantity)
            )
        )


async def _out(
    session: AsyncSession, user: User, transfer: StockTransfer, *, with_lines: bool
) -> TransferOut:
    branches = dict(
        (
            await session.execute(
                select(Branch.id, Branch.name).where(
                    Branch.id.in_([transfer.from_branch_id, transfer.to_branch_id])
                )
            )
        ).all()
    )
    who = await docs.names(session, {transfer.created_by, transfer.sent_by, transfer.received_by})
    lines = await _lines(session, transfer.id)
    out_lines: list[TransferLineOut] = []
    if with_lines:
        ids = {line.variant_id for line in lines}
        found = await docs.items(session, user.business_id, ids)
        stock = await docs.on_hand(session, transfer.from_branch_id, ids)
        for line in lines:
            item = found.get(line.variant_id)
            if item is None:
                continue
            out_lines.append(
                TransferLineOut(
                    **item.line(),
                    quantity=line.quantity,
                    received_quantity=line.received_quantity,
                    from_on_hand=stock.get(line.variant_id, ZERO),
                )
            )
        out_lines.sort(key=lambda x: (x.product_name.lower(), x.variant_name.lower()))
    received = [line.received_quantity for line in lines if line.received_quantity is not None]
    return TransferOut(
        id=transfer.id,
        number=label(transfer.number),
        status=transfer.status,
        from_branch_id=transfer.from_branch_id,
        from_name=branches.get(transfer.from_branch_id, ""),
        to_branch_id=transfer.to_branch_id,
        to_name=branches.get(transfer.to_branch_id, ""),
        note=transfer.note,
        units=sum((line.quantity for line in lines), ZERO),
        received_units=sum(received, ZERO) if transfer.status == "received" else None,
        created_at=transfer.created_at,
        created_by=who.get(transfer.created_by) if transfer.created_by else None,
        sent_at=transfer.sent_at,
        sent_by=who.get(transfer.sent_by) if transfer.sent_by else None,
        received_at=transfer.received_at,
        received_by=who.get(transfer.received_by) if transfer.received_by else None,
        lines=out_lines,
    )


async def create(session: AsyncSession, user: User, data: TransferIn) -> TransferOut:
    if data.from_branch_id == data.to_branch_id:
        raise AppError(422, "same_location", "Pick two different locations.")
    sender = await docs.branch_of(session, user, data.from_branch_id)
    receiver = await docs.branch_of(session, user, data.to_branch_id)
    # Either side may start one: the sender pushing stock, or the receiver asking for it.
    try:
        await docs.must_work_at(session, user, sender)
    except AppError:
        await docs.must_work_at(session, user, receiver)
    transfer = StockTransfer(
        business_id=user.business_id,
        number=await docs.next_number(session, StockTransfer, user.business_id),
        from_branch_id=sender.id,
        to_branch_id=receiver.id,
        note=data.note,
        created_by=user.id,
    )
    session.add(transfer)
    await session.flush()
    await _set_lines(session, user, transfer, data.lines)
    if data.send:
        await session.flush()
        return await send(session, user, transfer.id)
    await session.commit()
    return await _out(session, user, transfer, with_lines=True)


async def edit(session: AsyncSession, user: User, transfer_id: uuid.UUID, data: TransferEdit) -> TransferOut:
    transfer = await _get(session, user, transfer_id)
    if transfer.status != "draft":
        raise AppError(409, "not_draft", "Only a draft transfer can be changed.")
    if "note" in data.model_fields_set:
        transfer.note = data.note
    if data.lines is not None:
        await _set_lines(session, user, transfer, data.lines)
    await session.commit()
    return await _out(session, user, transfer, with_lines=True)


async def send(session: AsyncSession, user: User, transfer_id: uuid.UUID) -> TransferOut:
    transfer = await _get(session, user, transfer_id)
    if transfer.status != "draft":
        raise AppError(409, "not_draft", "This transfer was already sent.")
    sender = await docs.branch_of(session, user, transfer.from_branch_id)
    receiver = await docs.branch_of(session, user, transfer.to_branch_id)
    await docs.must_work_at(session, user, sender)
    lines = await _lines(session, transfer.id)
    if not lines:
        raise AppError(422, "no_items", "Add at least one item.")
    found = await docs.stock_items(
        session, user.business_id, [(line.variant_id, line.quantity) for line in lines]
    )
    stock = await docs.on_hand(session, sender.id, set(found))
    short = [
        found[line.variant_id].product_name
        for line in lines
        if stock.get(line.variant_id, ZERO) < line.quantity
    ]
    if short:
        raise AppError(
            409, "not_enough_stock", f"{sender.name} doesn't have enough of: {', '.join(short[:5])}."
        )
    note = f"Transfer {label(transfer.number)} to {receiver.name}"
    for line in lines:
        taken: list[LotPart] = []
        await change_stock(
            session,
            business_id=user.business_id,
            variant_id=line.variant_id,
            branch_id=sender.id,
            reason="transfer_out",
            change=-line.quantity,
            note=note,
            user_id=user.id,
            taken=taken,
        )
        line.lots = [part.as_json() for part in taken] or None
    transfer.status = "in_transit"
    transfer.sent_by = user.id
    transfer.sent_at = datetime.now(UTC)
    await session.commit()
    return await _out(session, user, transfer, with_lines=True)


async def receive(
    session: AsyncSession, user: User, transfer_id: uuid.UUID, data: TransferReceive
) -> TransferOut:
    transfer = await _get(session, user, transfer_id)
    if transfer.status != "in_transit":
        raise AppError(409, "not_in_transit", "Only a transfer on its way can be received.")
    receiver = await docs.branch_of(session, user, transfer.to_branch_id)
    await docs.must_work_at(session, user, receiver)
    lines = await _lines(session, transfer.id)
    got: dict[uuid.UUID, Decimal] = {line.variant_id: line.quantity for line in lines}
    if data.lines is not None:
        given = {line.variant_id: line.received for line in data.lines}
        if len(given) != len(data.lines):
            raise AppError(422, "duplicate_item", "An item is listed twice.")
        if not set(given) <= set(got):
            raise AppError(422, "not_on_transfer", "An item isn't on this transfer.")
        got.update(given)
    found = await docs.items(session, user.business_id, set(got))
    for line in lines:
        quantity = got[line.variant_id]
        item = found.get(line.variant_id)
        name = item.product_name if item else "an item"
        if quantity > line.quantity:
            raise AppError(
                422, "more_than_sent", f"More {name} than was sent. Add the extra as a new transfer."
            )
        if item and not item.decimals and quantity != quantity.to_integral_value():
            raise AppError(422, "whole_numbers", f"{name} is counted in whole numbers.")
    sender = await session.get(Branch, transfer.from_branch_id)
    note = f"Transfer {label(transfer.number)} from {sender.name if sender else 'another location'}"
    for line in lines:
        line.received_quantity = docs.q3(got[line.variant_id])
        if line.received_quantity > 0:
            await change_stock(
                session,
                business_id=user.business_id,
                variant_id=line.variant_id,
                branch_id=receiver.id,
                reason="transfer_in",
                change=line.received_quantity,
                note=note,
                user_id=user.id,
                lots_in=first_part(_parts(line), line.received_quantity),
            )
    if data.note:
        transfer.note = f"{transfer.note}\n{data.note}" if transfer.note else data.note
    transfer.status = "received"
    transfer.received_by = user.id
    transfer.received_at = datetime.now(UTC)
    await session.commit()
    return await _out(session, user, transfer, with_lines=True)


async def cancel(session: AsyncSession, user: User, transfer_id: uuid.UUID) -> TransferOut:
    transfer = await _get(session, user, transfer_id)
    if transfer.status not in ("draft", "in_transit"):
        raise AppError(409, "cant_cancel", "A received transfer can't be cancelled.")
    sender = await docs.branch_of(session, user, transfer.from_branch_id, open_only=False)
    if transfer.status == "in_transit":
        await docs.must_work_at(session, user, sender)
        for line in await _lines(session, transfer.id):
            await change_stock(
                session,
                business_id=user.business_id,
                variant_id=line.variant_id,
                branch_id=sender.id,
                reason="transfer_in",
                change=line.quantity,
                note=f"Transfer {label(transfer.number)} cancelled, stock back",
                user_id=user.id,
                lots_in=_parts(line),
            )
    transfer.status = "cancelled"
    transfer.cancelled_at = datetime.now(UTC)
    await session.commit()
    return await _out(session, user, transfer, with_lines=True)


async def get(session: AsyncSession, user: User, transfer_id: uuid.UUID) -> TransferOut:
    return await _out(session, user, await _get(session, user, transfer_id), with_lines=True)


async def listing(
    session: AsyncSession,
    user: User,
    *,
    branch_id: uuid.UUID | None,
    status: str | None,
    page: int,
    page_size: int,
) -> TransferPage:
    query = select(StockTransfer).where(StockTransfer.business_id == user.business_id)
    if branch_id:
        query = query.where(
            (StockTransfer.from_branch_id == branch_id) | (StockTransfer.to_branch_id == branch_id)
        )
    if status:
        query = query.where(StockTransfer.status == status)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        query.order_by(StockTransfer.number.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    return TransferPage(
        items=[await _out(session, user, t, with_lines=False) for t in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
