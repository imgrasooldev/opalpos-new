"""What to order, from how fast items sell."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from httpx import AsyncClient
from sqlalchemy import update

from app.core.database import SessionLocal
from app.modules.auth.models import Role
from app.modules.catalog.models import Variant
from app.modules.inventory.models import StockLevel, StockMovement
from app.modules.purchasing.forecast import days_without
from app.modules.sales.models import Sale, SaleLine
from tests.test_business import add_user
from tests.test_registers import _call
from tests.test_stock_ops import _shop

NOW = datetime(2026, 6, 30, tzinfo=UTC)


def _ago(days: float) -> datetime:
    return NOW - timedelta(days=days)


def test_days_with_none_left() -> None:
    def out(*moves: tuple[float, int, int, str]) -> Decimal:
        rows = [(_ago(d), Decimal(change), Decimal(after), reason) for d, change, after, reason in moves]
        return days_without(rows, _ago(30), NOW)

    assert out() == 0
    assert out((20, -5, 0, "sale")) == 20  # ran out, still out
    assert out((20, -5, 0, "sale"), (12, 10, 10, "purchase")) == 8
    assert out((25, 10, 10, "initial")) == 5  # first came in 5 days after the start
    # Sold below zero: it was there, only never received in the system.
    assert out((20, -1, 0, "sale"), (10, -1, -1, "sale"), (1, -1, -2, "sale")) == 1


async def _sold(s: dict[str, Any], variant: dict[str, Any], days_ago: float, n: int, back: int = 0) -> None:
    async with SessionLocal() as session:
        row = await session.get(Variant, uuid.UUID(variant["id"]))
        assert row is not None
        sale = Sale(
            business_id=row.business_id,
            branch_id=uuid.UUID(s["main"]["id"]),
            number=int(days_ago * 100) + n,
            code=uuid.uuid4().hex[:12],
            subtotal=Decimal(20 * n),
            total=Decimal(20 * n),
            created_at=datetime.now(UTC) - timedelta(days=days_ago),
        )
        session.add(sale)
        await session.flush()
        session.add(
            SaleLine(
                sale_id=sale.id,
                variant_id=row.id,
                product_name="Geek Bar",
                quantity=Decimal(n),
                returned=Decimal(back),
                unit_price=Decimal(20),
                total=Decimal(20 * n),
            )
        )
        await session.commit()


async def _older(s: dict[str, Any]) -> None:
    """The items and their first stock are 60 days old."""
    ids = [uuid.UUID(s[v]["id"]) for v in ("mango", "mint")]
    old = datetime.now(UTC) - timedelta(days=60)
    async with SessionLocal() as session:
        await session.execute(update(Variant).where(Variant.id.in_(ids)).values(created_at=old))
        await session.execute(
            update(StockMovement).where(StockMovement.variant_id.in_(ids)).values(created_at=old)
        )
        await session.commit()


async def test_order_by_how_fast_it_sells(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango, mint = s["owner"], s["main"], s["mango"], s["mint"]
    url = f"purchase-orders/forecast?branch_id={main['id']}"
    await _older(s)
    assert await _call(client, "GET", owner, url) == []  # nothing sold, no reorder points

    # 30 mango in 30 days (2 more came back): 1 a day, 10 left. Mint: 3 sold, 4 left.
    await _sold(s, mango, 40, 5)
    await _sold(s, mango, 20, 22, back=2)
    await _sold(s, mango, 3, 10)
    await _sold(s, mint, 5, 3)
    rows = await _call(client, "GET", owner, url)
    assert [r["variant_id"] for r in rows] == [mango["id"]]
    row = rows[0]
    assert Decimal(row["sold"]) == 30 and abs(Decimal(row["per_day"]) - 1) < Decimal("0.01")
    assert Decimal(row["days_left"]) == 10 and Decimal(row["suggested"]) == 4 and row["low"] is False

    # For longer: more, and mint too. What runs out first comes first.
    rows = await _call(client, "GET", owner, f"{url}&cover=60")
    assert [(r["variant_id"], Decimal(r["suggested"])) for r in rows] == [(mango["id"], 50), (mint["id"], 2)]
    # The other store sold none.
    assert await _call(client, "GET", owner, f"purchase-orders/forecast?branch_id={s['uptown']['id']}") == []
    await _call(client, "GET", owner, f"{url}&days=3", None, 422)

    # On a draft order: not listed again.
    supplier = await _call(client, "POST", owner, "suppliers", {"name": "Vapor Supply"}, 201)
    body = {
        "supplier_id": supplier["id"],
        "branch_id": main["id"],
        "lines": [{"variant_id": mango["id"], "quantity": "4", "unit_cost": "10"}],
    }
    await _call(client, "POST", owner, "purchase-orders", body, 201)
    assert await _call(client, "GET", owner, url) == []


async def test_days_out_of_stock_and_low_items(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango, mint = s["owner"], s["main"], s["mango"], s["mint"]
    await _older(s)
    await _sold(s, mango, 50, 1)
    await _sold(s, mango, 22, 10)  # all 10 gone in 8 days, then none for 22
    async with SessionLocal() as session:
        row = await session.get(Variant, uuid.UUID(mango["id"]))
        assert row is not None
        branch = uuid.UUID(main["id"])
        session.add(
            StockMovement(
                business_id=row.business_id,
                variant_id=row.id,
                branch_id=branch,
                change=Decimal(-10),
                quantity_after=Decimal(0),
                reason="sale",
                created_at=datetime.now(UTC) - timedelta(days=22),
            )
        )
        await session.execute(
            update(StockLevel)
            .where(StockLevel.variant_id == row.id, StockLevel.branch_id == branch)
            .values(quantity=0)
        )
        await session.commit()
    # Mint sells nothing, but is at its reorder point.
    await _call(
        client,
        "PUT",
        owner,
        "inventory/reorder",
        {
            "branch_id": main["id"],
            "lines": [{"variant_id": mint["id"], "reorder_point": "5", "restock_to": "12"}],
        },
    )
    rows = await _call(client, "GET", owner, f"purchase-orders/forecast?branch_id={main['id']}")
    assert [r["variant_id"] for r in rows] == [mango["id"], mint["id"]]
    # 10 in 8 days, not 10 in 30.
    assert abs(Decimal(rows[0]["per_day"]) - Decimal("1.25")) < Decimal("0.01")
    assert Decimal(rows[0]["days_left"]) == 0 and Decimal(rows[0]["suggested"]) == 18
    assert rows[1]["low"] is True and rows[1]["days_left"] is None and Decimal(rows[1]["suggested"]) == 8


async def test_product_list_counts_and_sales(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango, mint = s["owner"], s["main"], s["mango"], s["mint"]
    listed = (await _call(client, "GET", owner, "products"))["items"]
    vape = next(r["id"] for r in listed if r["variants"] > 1)

    async def add(name: str, **more: Any) -> str:
        variant = {"price": "5", "barcode": name, **more.pop("variant", {})}
        body = {"name": name, "variants": [variant], **more}
        return str((await _call(client, "POST", owner, "products", body, 201))["id"])

    async def names(stock: str) -> set[str]:
        return {r["name"] for r in (await _call(client, "GET", owner, f"products?stock={stock}"))["items"]}

    before = await _call(client, "GET", owner, "products/counts")
    await add("free", variant={"price": "0"})
    await add("typed", price_type="variable", variant={"price": "0"})
    await add("no code", variant={"barcode": None}, track_stock=False)
    await add("other code", variant={"barcode": None, "packs": [{"units": 1, "barcode": "X1"}]})
    await add("carton code", variant={"barcode": None, "packs": [{"units": 10, "barcode": "X10"}]})
    after = await _call(client, "GET", owner, "products/counts")
    assert {k: after[k] - before[k] for k in after} == {
        "all": 5,
        "low": 0,
        "out": 4,
        "no_price": 1,
        "no_barcode": 2,
    }
    assert await names("no_price") == {"free"}
    assert {"no code", "carton code"} <= await names("no_barcode")
    for kind in ("low", "out", "no_price", "no_barcode"):
        assert len(await names(kind)) == after[kind]
    assert (await _call(client, "GET", owner, "products/counts?search=carton"))["all"] == 1
    assert (await _call(client, "GET", owner, "products/counts?search=nothing-like-this"))["low"] == 0

    # 7 mango (2 came back) and 3 mint; the one from 40 days ago is too old.
    await _sold(s, mango, 0, 7, back=2)
    await _sold(s, mint, 10, 3)
    await _sold(s, mango, 40, 50)
    other = await add("quiet")
    url = f"products/sales?ids={vape}&ids={other}"
    (row,) = await _call(client, "GET", owner, url)
    daily = [Decimal(n) for n in row["daily"]]
    assert row["product_id"] == vape and Decimal(row["sold"]) == 8
    assert len(daily) == 30 and daily[-1] == 5 and sum(daily) == 8
    assert {k: Decimal(v) for k, v in row["variants"].items()} == {mango["id"]: 5, mint["id"]: 3}
    assert len(await _call(client, "GET", owner, f"{url}&branch_id={main['id']}")) == 1
    assert await _call(client, "GET", owner, f"{url}&branch_id={uuid.uuid4()}") == []

    best = (await _call(client, "GET", owner, "products?sort=-sold"))["items"]
    assert best[0]["id"] == vape
    assert (await _call(client, "GET", owner, "products?sort=sold"))["items"][-1]["id"] == vape

    cashier = await add_user(client, owner, Role.Cashier)
    await _call(client, "GET", cashier, "products/counts")
    await _call(client, "GET", cashier, url, code=403)
    await _call(client, "GET", cashier, "products?sort=-sold", code=403)


async def test_order_what_ran_out_without_an_alert(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main = s["owner"], s["main"]
    url = f"purchase-orders/suggest?branch_id={main['id']}"
    before = await _call(client, "GET", owner, url)
    for name, more in (
        ("Gone", {}),
        ("Untracked", {"track_stock": False}),
        ("Archived", {"is_active": False}),
    ):
        body = {"name": name, "variants": [{"price": "5"}], **more}
        await _call(client, "POST", owner, "products", body, 201)
    assert await _call(client, "GET", owner, url) == before
    rows = await _call(client, "GET", owner, f"{url}&out_of_stock=true")
    assert rows[: len(before)] == before
    extra = rows[len(before) :]
    assert {r["product_name"] for r in extra} == {"Gone"}
    assert extra[0]["reorder_point"] is None and Decimal(extra[0]["suggested"]) == 1
