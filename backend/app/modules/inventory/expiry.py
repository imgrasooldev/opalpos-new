"""Expiry batches: what expires soon or already has, per location, and writing expired stock off."""

import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.business.models import Branch, Business
from app.modules.catalog.models import Product, Variant
from app.modules.catalog.packs import has_code
from app.modules.inventory import items as docs
from app.modules.inventory.models import StockLot
from app.modules.inventory.schemas import AlertSettings, ExpiryPage, ExpiryRow, ExpiryStatus, LotEdit
from app.modules.inventory.service import change_stock, variant_name
from app.modules.staff.service import today_for

ZERO = Decimal(0)


async def settings(session: AsyncSession, user: User) -> AlertSettings:
    business = await session.get(Business, user.business_id)
    assert business is not None
    return AlertSettings(
        expiry_warn_days=business.expiry_warn_days, stock_alert_email=business.stock_alert_email
    )


async def save_settings(session: AsyncSession, user: User, data: AlertSettings) -> AlertSettings:
    business = await session.get(Business, user.business_id)
    assert business is not None
    business.expiry_warn_days = data.expiry_warn_days
    business.stock_alert_email = data.stock_alert_email
    await session.commit()
    return data


async def lots(
    session: AsyncSession,
    user: User,
    *,
    branch_id: uuid.UUID | None,
    status: ExpiryStatus,
    search: str | None,
    show_cost: bool,
    page: int,
    page_size: int,
) -> ExpiryPage:
    business = await session.get(Business, user.business_id)
    assert business is not None
    today = await today_for(session, user.business_id)
    soon = today + timedelta(days=business.expiry_warn_days)
    base = (
        select(StockLot, Variant, Product.name, Branch.name)
        .join(Variant, Variant.id == StockLot.variant_id)
        .join(Product, Product.id == Variant.product_id)
        .join(Branch, Branch.id == StockLot.branch_id)
        .where(StockLot.business_id == user.business_id, StockLot.quantity > 0)
    )
    if branch_id:
        base = base.where(StockLot.branch_id == branch_id)
    if search and search.strip():
        text = search.strip().lower()
        base = base.where(
            func.lower(Product.name).like(f"%{text}%")
            | (func.lower(Variant.sku) == text)
            | (Variant.barcode == search.strip())
            | has_code(user.business_id, text)
            | (func.lower(StockLot.lot_code) == text)
        )
    ids = base.with_only_columns(StockLot.id)
    counts = (
        await session.execute(
            select(
                func.coalesce(func.sum(case((StockLot.expires_on < today, 1), else_=0)), 0),
                func.coalesce(
                    func.sum(
                        case(((StockLot.expires_on >= today) & (StockLot.expires_on <= soon), 1), else_=0)
                    ),
                    0,
                ),
            ).where(StockLot.id.in_(ids))
        )
    ).one()
    query = base
    if status == "expired":
        query = query.where(StockLot.expires_on < today)
    elif status == "soon":
        query = query.where(StockLot.expires_on >= today, StockLot.expires_on <= soon)
    total = (
        await session.scalar(
            select(func.count()).select_from(query.with_only_columns(StockLot.id).subquery())
        )
        or 0
    )
    rows = await session.execute(
        query.order_by(StockLot.expires_on, Product.name, StockLot.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = []
    for lot, variant, product, branch in rows:
        cost = variant.cost if show_cost else None
        items.append(
            ExpiryRow(
                id=lot.id,
                variant_id=variant.id,
                product_name=product,
                variant_name=variant_name(list(variant.option_values or [])),
                sku=variant.sku,
                branch_id=lot.branch_id,
                branch_name=branch,
                lot_code=lot.lot_code,
                expires_on=lot.expires_on,
                days_left=(lot.expires_on - today).days,
                quantity=lot.quantity,
                value=docs.q2(cost * lot.quantity) if cost is not None else None,
            )
        )
    return ExpiryPage(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        expired=int(counts[0]),
        expiring_soon=int(counts[1]),
        warn_days=business.expiry_warn_days,
        today=today,
    )


async def _lot(session: AsyncSession, user: User, lot_id: uuid.UUID) -> StockLot:
    lot = await session.get(StockLot, lot_id)
    if lot is None or lot.business_id != user.business_id:
        raise AppError(404, "not_found", "Batch not found.")
    branch = await docs.branch_of(session, user, lot.branch_id)
    await docs.must_work_at(session, user, branch)
    return lot


async def edit_lot(session: AsyncSession, user: User, lot_id: uuid.UUID, data: LotEdit) -> None:
    lot = await _lot(session, user, lot_id)
    lot.expires_on = data.expires_on
    lot.lot_code = data.lot_code or None
    await session.commit()


async def write_off(session: AsyncSession, user: User, lot_id: uuid.UUID, note: str | None) -> None:
    """Take what is left of this batch off stock as expired."""
    lot = await _lot(session, user, lot_id)
    quantity = Decimal(lot.quantity)
    if quantity <= 0:
        raise AppError(409, "nothing_left", "Nothing is left of this batch.")
    lot.quantity = ZERO
    label = f"Expired {lot.expires_on:%m/%d/%Y}" + (f", batch {lot.lot_code}" if lot.lot_code else "")
    await change_stock(
        session,
        business_id=user.business_id,
        variant_id=lot.variant_id,
        branch_id=lot.branch_id,
        reason="expired",
        change=-quantity,
        note=f"{label}. {note}" if note else label,
        user_id=user.id,
        use_lots=False,
    )
    await session.commit()
