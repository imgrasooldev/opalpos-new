"""What to order at a location, from how fast each item sells there.

Speed = sold (less what came back) / days it could be sold. Days with none left don't count, or an
item that ran out would look slow. Low items (at their reorder point) are listed too, selling or not.
"""

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import utcnow
from app.modules.auth.models import User
from app.modules.catalog.models import Product, Variant
from app.modules.catalog.packs import of_variants
from app.modules.inventory import items as docs
from app.modules.inventory.models import StockLevel, StockMovement
from app.modules.purchasing.schemas import Forecast
from app.modules.purchasing.service import incoming
from app.modules.sales.models import Sale, SaleLine

ZERO = Decimal(0)
TENTH = Decimal("0.1")
# A few good days are not a trend: the speed is never worked out over less than this.
FEWEST_DAYS = 7
MOST_ITEMS = 1000


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _days(span: timedelta) -> Decimal:
    return Decimal(str(span.total_seconds())) / 86_400


def days_without(
    moves: Iterable[tuple[datetime, Decimal, Decimal, str]], start: datetime, now: datetime
) -> Decimal:
    """Days with none on hand. `moves`: (when, change, quantity after, reason), oldest first.

    Shops also sell what the system says they don't have; a stretch that ends with a sale counts as in stock.
    """
    out, since, left = timedelta(0), start, None
    for at, change, after, reason in moves:
        at = max(_utc(at), start)
        if after - change <= 0 and reason != "sale":
            out += at - since
        since, left = at, after
    if left is not None and left <= 0:
        out += now - since
    return _days(out)


async def forecast(
    session: AsyncSession,
    user: User,
    branch_id: uuid.UUID,
    *,
    days: int,
    cover: int,
    supplier_id: uuid.UUID | None = None,
) -> list[Forecast]:
    """Items that won't last `cover` days at the speed of the last `days` days, soonest to run out first."""
    branch = await docs.branch_of(session, user, branch_id)
    now = utcnow()
    first_sale = await session.scalar(
        select(func.min(Sale.created_at)).where(Sale.branch_id == branch.id, Sale.kind == "sale")
    )
    start = now - timedelta(days=days)
    if first_sale is not None:
        start = max(start, _utc(first_sale))

    sold = (
        select(SaleLine.variant_id, func.sum(SaleLine.quantity - SaleLine.returned).label("n"))
        .join(Sale, Sale.id == SaleLine.sale_id)
        .where(
            Sale.business_id == user.business_id,
            Sale.branch_id == branch.id,
            Sale.kind == "sale",
            Sale.created_at >= start,
            SaleLine.variant_id.is_not(None),
        )
        .group_by(SaleLine.variant_id)
        .subquery()
    )
    level = select(StockLevel).where(StockLevel.branch_id == branch.id).subquery()
    have = func.coalesce(level.c.quantity, 0)
    point = func.coalesce(level.c.reorder_point, Variant.reorder_point)
    query = (
        select(
            Variant.id,
            have,
            point,
            level.c.restock_to,
            Variant.cost,
            Product.supplier_id,
            Variant.supplier_code,
            Variant.created_at,
            sold.c.n,
        )
        .join(Product, Product.id == Variant.product_id)
        .outerjoin(level, level.c.variant_id == Variant.id)
        .outerjoin(sold, sold.c.variant_id == Variant.id)
        .where(
            Variant.business_id == user.business_id,
            Variant.is_active,
            Product.is_active,
            Product.track_stock,
            or_(sold.c.n > 0, and_(point.is_not(None), have <= point)),
        )
    )
    if supplier_id:
        query = query.where(or_(Product.supplier_id == supplier_id, Product.supplier_id.is_(None)))
    rows = (await session.execute(query)).all()

    # Only the items that were out at some time need their stock history read.
    ran_out = (
        select(StockMovement.variant_id)
        .join(sold, sold.c.variant_id == StockMovement.variant_id)
        .where(
            StockMovement.business_id == user.business_id,
            StockMovement.branch_id == branch.id,
            StockMovement.created_at >= start,
            or_(
                StockMovement.quantity_after <= 0,
                StockMovement.quantity_after - StockMovement.change <= 0,
            ),
        )
        .distinct()
    )
    history: dict[uuid.UUID, list[tuple[datetime, Decimal, Decimal, str]]] = {}
    for variant_id, at, change, after, reason in await session.execute(
        select(
            StockMovement.variant_id,
            StockMovement.created_at,
            StockMovement.change,
            StockMovement.quantity_after,
            StockMovement.reason,
        )
        .where(
            StockMovement.business_id == user.business_id,
            StockMovement.branch_id == branch.id,
            StockMovement.created_at >= start,
            StockMovement.variant_id.in_(ran_out),
        )
        .order_by(StockMovement.created_at, StockMovement.id)
    ):
        history.setdefault(variant_id, []).append((at, Decimal(change), Decimal(after), reason))

    # Drafts count too, so what is on one isn't listed again.
    waiting = await incoming(session, user.business_id, branch.id, None, with_drafts=True)
    wanted: list[tuple[Decimal, uuid.UUID, dict[str, object]]] = []
    for variant_id, quantity, low_at, restock, cost, supplier, code, made, n in rows:
        on_hand, count = Decimal(quantity or 0), max(Decimal(n or 0), ZERO)
        on_order = waiting.get(variant_id, ZERO)
        begin = max(start, _utc(made))
        selling = max(
            _days(now - begin) - days_without(history.get(variant_id, []), begin, now), Decimal(FEWEST_DAYS)
        )
        speed = count / selling
        need = speed * cover - max(on_hand, ZERO) - on_order
        is_low = low_at is not None and on_hand <= Decimal(low_at)
        if is_low:
            upto = Decimal(restock) if restock is not None else max(Decimal(low_at) * 2, Decimal(1))
            need = max(need, upto - on_hand - on_order)
        if need <= 0:
            continue
        lasts = max(on_hand, ZERO) / speed if speed else None
        wanted.append(
            (
                # Out and not selling: after what sells and is about to run out.
                lasts if lasts is not None else Decimal(cover),
                variant_id,
                {
                    "on_hand": on_hand,
                    "on_order": on_order,
                    "sold": docs.q3(count),
                    "per_day": docs.q3(speed),
                    "days_left": lasts.quantize(TENTH) if lasts is not None else None,
                    "low": is_low,
                    "suggested": need,
                    "unit_cost": cost,
                    "supplier_id": supplier,
                    "supplier_code": code,
                },
            )
        )
    wanted.sort(key=lambda w: (w[0], str(w[1])))
    del wanted[MOST_ITEMS:]
    ids = {variant_id for _, variant_id, _ in wanted}
    found = await docs.items(session, user.business_id, ids)
    packs = await of_variants(session, ids)
    out: list[Forecast] = []
    for _, variant_id, values in wanted:
        item = found.get(variant_id)
        if item is None:
            continue
        need = Decimal(str(values["suggested"]))
        if not item.decimals:
            need = need.to_integral_value(rounding=ROUND_CEILING)
        values["suggested"] = docs.q3(max(need, docs.THOUSANDTH))
        out.append(Forecast.model_validate(item.line() | values | {"packs": packs.get(variant_id, [])}))
    return out
