"""Slow stock: what sits on the shelf without a sale, and the money stuck in it."""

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
from tests.test_auth import register
from tests.test_business import add_user
from tests.test_forecast import _older, _sold
from tests.test_registers import _call
from tests.test_stock_ops import _shop


def _ids(page: dict[str, Any]) -> list[str]:
    return [row["variant_id"] for row in page["items"]]


async def _moved(
    variant: dict[str, Any], branch: dict[str, Any], days_ago: float, change: int, after: int, reason: str
) -> None:
    """A stock change in the past, and the stock as it is now."""
    async with SessionLocal() as session:
        row = await session.get(Variant, uuid.UUID(variant["id"]))
        assert row is not None
        key = (row.id, uuid.UUID(branch["id"]))
        session.add(
            StockMovement(
                business_id=row.business_id,
                variant_id=key[0],
                branch_id=key[1],
                change=Decimal(change),
                quantity_after=Decimal(after),
                reason=reason,
                created_at=datetime.now(UTC) - timedelta(days=days_ago),
            )
        )
        level = await session.get(StockLevel, key)
        if level is None:
            level = StockLevel(variant_id=key[0], branch_id=key[1], business_id=row.business_id)
            session.add(level)
        level.quantity = Decimal(after)
        await session.commit()


async def test_what_did_not_sell(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, mango, mint = s["owner"], s["mango"], s["mint"]
    url = "inventory/slow?days=30"
    # It came in today: it gets its time first.
    assert (await _call(client, "GET", owner, url))["total"] == 0

    await _older(s)
    page = await _call(client, "GET", owner, url)
    assert _ids(page) == [mango["id"], mint["id"]]  # most money first
    assert page["days"] == 30 and page["total"] == 2 and page["without_cost"] == 0
    assert [Decimal(page[k]) for k in ("units", "value_at_cost", "value_at_price")] == [14, 140, 280]
    row = page["items"][0]
    assert row["last_sold_at"] is None and row["idle_days"] == 60 and row["category"] == "Disposables"
    assert row["variant_name"] == "Mango" and Decimal(row["value_at_cost"]) == 100

    # Sold 5 days ago: off the list. Sold 45 days ago: on it, and the clock starts at that sale.
    await _sold(s, mango, 5, 1)
    await _sold(s, mint, 45, 1)
    page = await _call(client, "GET", owner, url)
    assert _ids(page) == [mint["id"]] and page["items"][0]["idle_days"] == 45
    assert page["items"][0]["last_sold_at"] is not None
    assert (await _call(client, "GET", owner, "inventory/slow?days=50"))["total"] == 0
    for days in (6, 731):
        await _call(client, "GET", owner, f"inventory/slow?days={days}", None, 422)


async def test_returned_sale_and_order(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, mango, mint = s["owner"], s["mango"], s["mint"]
    await _older(s)
    await _sold(s, mango, 40, 2)
    await _sold(s, mint, 3, 1, back=1)  # all of it came back: not a sale
    url = "inventory/slow?days=30"
    assert _ids(await _call(client, "GET", owner, url)) == [mango["id"], mint["id"]]
    assert _ids(await _call(client, "GET", owner, f"{url}&sort=idle")) == [mint["id"], mango["id"]]

    # One a page: the totals are still for all of them.
    second = await _call(client, "GET", owner, f"{url}&page=2&page_size=1")
    assert _ids(second) == [mint["id"]] and second["total"] == 2 and Decimal(second["units"]) == 14
    assert _ids(await _call(client, "GET", owner, f"{url}&search=gb-t")) == [mint["id"]]
    assert (await _call(client, "GET", owner, f"{url}&category_id={s['category']['id']}"))["total"] == 2
    assert (await _call(client, "GET", owner, f"{url}&category_id={uuid.uuid4()}"))["total"] == 0


async def test_back_in_stock_gets_its_time(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango, mint = s["owner"], s["main"], s["mango"], s["mint"]
    await _older(s)
    url = "inventory/slow?days=30"
    # Mango was out and came back last week. Mint got more while it still had some: that changes nothing.
    await _moved(mango, main, 20, -10, 0, "sale")
    await _moved(mango, main, 7, 12, 12, "purchase")
    await _moved(mint, main, 7, 6, 10, "purchase")
    page = await _call(client, "GET", owner, url)
    assert _ids(page) == [mint["id"]] and Decimal(page["units"]) == 10

    # Nothing left: no money stuck.
    await _moved(mint, main, 1, -10, 0, "damaged")
    assert (await _call(client, "GET", owner, url))["total"] == 0


async def test_one_location_or_the_whole_shop(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, uptown, mango, mint = s["owner"], s["main"], s["uptown"], s["mango"], s["mint"]
    await _older(s)
    await _moved(mango, main, 5, -10, 0, "transfer_out")
    await _moved(mango, uptown, 5, 10, 10, "transfer_in")
    await _sold(s, mint, 2, 1)  # at main
    await _moved(mint, uptown, 50, 3, 3, "purchase")

    # New at Uptown, but the shop has had it for 60 days. Mint sells at main, and not at Uptown.
    assert _ids(await _call(client, "GET", owner, "inventory/slow?days=30")) == [mango["id"]]
    at = "inventory/slow?days=30&branch_id="
    there = await _call(client, "GET", owner, at + uptown["id"])
    assert _ids(there) == [mint["id"]] and Decimal(there["units"]) == 3
    assert (await _call(client, "GET", owner, at + main["id"]))["total"] == 0
    await _call(client, "GET", owner, at + str(uuid.uuid4()), None, 404)


async def test_costs_and_other_shops(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, mango, mint = s["owner"], s["mango"], s["mint"]
    await _older(s)
    async with SessionLocal() as session:
        await session.execute(
            update(Variant).where(Variant.id == uuid.UUID(mango["id"])).values(cost=None, price=Decimal(1))
        )
        await session.commit()
    url = "inventory/slow?days=30"
    # Mango has no cost: it is counted apart, not as $0 of nothing.
    page = await _call(client, "GET", owner, url)
    assert _ids(page) == [mint["id"], mango["id"]] and page["without_cost"] == 1
    assert Decimal(page["value_at_cost"]) == 40 and page["items"][1]["value_at_cost"] is None

    # A cashier may not see stock at all; with only inventory.view there are no costs.
    cashier = await add_user(client, owner, Role.Cashier)
    role = next(r for r in await _call(client, "GET", owner, "team/roles") if r["name"] == "Cashier")
    kept = [p for p in role["permissions"] if not p.startswith("inventory.")]
    await _call(client, "PATCH", owner, f"team/roles/{role['id']}", {"permissions": kept})
    await _call(client, "GET", cashier, url, None, 403)
    await _call(
        client, "PATCH", owner, f"team/roles/{role['id']}", {"permissions": [*kept, "inventory.view"]}
    )
    page = await _call(client, "GET", cashier, url)
    assert page["total"] == 2 and page["value_at_cost"] is None and page["without_cost"] is None
    assert all(r["cost"] is None and r["value_at_cost"] is None for r in page["items"])
    assert Decimal(page["value_at_price"]) == 90

    other = await register(
        client,
        business_name="Other Shop",
        username="other.owner",
        email="other@example.com",
        phone="+12125550177",
    )
    assert (await _call(client, "GET", other, url))["total"] == 0
    await _call(client, "GET", other, f"{url}&branch_id={s['main']['id']}", None, 404)
