"""Loss report: damaged, stolen, lost and expired stock, and the money it cost."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from httpx import AsyncClient
from sqlalchemy import update

from app.core.database import SessionLocal
from app.modules.auth.models import Role
from app.modules.catalog.models import Variant
from app.modules.inventory.models import StockMovement
from tests.test_auth import register
from tests.test_business import add_user
from tests.test_registers import _call
from tests.test_stock_ops import _shop


async def _adjust(
    client: AsyncClient, s: dict[str, Any], variant: str, reason: str, n: str, **more: Any
) -> None:
    who, branch = more.pop("who", s["owner"]), more.pop("branch", s["main"])
    line = {"variant_id": s[variant]["id"], "quantity": n, **more}
    await _call(
        client,
        "POST",
        who,
        "inventory/adjust",
        {"branch_id": branch["id"], "reason": reason, "lines": [line]},
    )


async def _set(model: Any, where: Any, **values: Any) -> None:
    async with SessionLocal() as session:
        await session.execute(update(model).where(where).values(**values))
        await session.commit()


async def test_what_was_lost_and_what_it_cost(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango = s["owner"], s["main"], s["mango"]
    empty = await _call(client, "GET", owner, "reports/losses")
    assert empty["current"]["times"] == 0 and empty["current"]["cost"] == "0.00" and empty["items"] == []
    assert [r["reason"] for r in empty["reasons"]] == ["damaged", "theft", "lost", "expired"]

    manager = await add_user(client, owner, Role.Manager)
    await _adjust(client, s, "mango", "damaged", "2")
    await _adjust(client, s, "mango", "theft", "1", who=manager)
    await _adjust(client, s, "mint", "lost", "1")
    # The cost goes up later: what was lost before still cost 10.
    await _set(Variant, Variant.id == uuid.UUID(mango["id"]), cost=Decimal(15))
    soon = str(date.today() + timedelta(days=3))
    await _adjust(client, s, "mango", "received", "2", expires_on=soon)
    lot = (await _call(client, "GET", owner, "inventory/expiry?status=all"))["items"][0]
    await _call(client, "POST", owner, f"inventory/lots/{lot['id']}/write-off", {})

    r = await _call(client, "GET", owner, "reports/losses")
    now = r["current"]
    assert (now["times"], now["units"], now["cost"], now["retail"]) == (4, "6.000", "70.00", "120.00")
    assert now["units_without_cost"] == "0" and r["show_cost"] is True and r["previous"]["times"] == 0
    assert {x["reason"]: (x["units"], x["cost"]) for x in r["reasons"]} == {
        "damaged": ("2.000", "20.00"),
        "theft": ("1.000", "10.00"),
        "lost": ("1.000", "10.00"),
        "expired": ("2.000", "30.00"),
    }
    first = r["items"][0]
    assert first["name"] == "Geek Bar · Mango" and first["sku"] == "GB-M" and first["cost"] == "60.00"
    assert first["reasons"] == {"damaged": "2.000", "theft": "1.000", "expired": "2.000"}
    assert [(x["name"], x["times"]) for x in r["staff"]] == [("Owner One", 3), ("Manager One", 1)]
    assert [(x["id"], x["cost"]) for x in r["locations"]] == [(main["id"], "70.00")]
    assert [x["name"] for x in r["categories"]] == ["Disposables"]
    assert sum(Decimal(p["cost"]) for p in r["points"]) == 70 and len(r["points"]) == 30


async def test_counts_sales_and_moves_are_not_losses(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, uptown, mango = s["owner"], s["main"], s["uptown"], s["mango"]
    await _adjust(client, s, "mango", "recount", "7")  # 3 missing
    await _adjust(client, s, "mint", "recount", "5")  # 1 more than it said
    await _adjust(client, s, "mint", "recount", "5")  # as it said
    move = {
        "from_branch_id": main["id"],
        "to_branch_id": uptown["id"],
        "send": True,
        "lines": [{"variant_id": mango["id"], "quantity": "2"}],
    }
    await _call(client, "POST", owner, "inventory/transfers", move, 201)
    r = await _call(client, "GET", owner, "reports/losses")
    assert r["current"]["times"] == 0 and r["items"] == []
    missing, found = r["counts"]["missing"], r["counts"]["found"]
    assert (missing["times"], missing["units"], missing["cost"]) == (1, "3.000", "30.00")
    assert (found["times"], found["units"], found["cost"]) == (1, "1.000", "10.00")


async def test_days_and_locations(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, uptown, mango = s["owner"], s["main"], s["uptown"], s["mango"]
    await _adjust(client, s, "mango", "damaged", "4")
    # As written down 40 days ago, before costs were kept: today's cost counts.
    await _set(
        StockMovement,
        StockMovement.reason == "damaged",
        created_at=datetime.now(UTC) - timedelta(days=40),
        unit_cost=None,
    )
    await _adjust(client, s, "mint", "initial", "3", branch=uptown)
    await _adjust(client, s, "mint", "theft", "1", branch=uptown)
    r = await _call(client, "GET", owner, "reports/losses")
    assert r["current"]["cost"] == "10.00" and r["previous"]["cost"] == "40.00"
    here = await _call(client, "GET", owner, f"reports/losses?branch_id={main['id']}")
    assert here["current"]["times"] == 0 and here["previous"]["times"] == 1
    there = await _call(client, "GET", owner, f"reports/losses?branch_id={uptown['id']}")
    assert there["current"]["times"] == 1
    day = str(date.today() - timedelta(days=60))
    longer = await _call(client, "GET", owner, f"reports/losses?from={day}")
    assert longer["current"]["cost"] == "50.00" and longer["unit"] == "week"
    await _call(client, "GET", owner, "reports/losses?from=2026-05-02&to=2026-05-01", None, 422)

    # No cost saved at all: said so, not shown as $0.
    await _set(Variant, Variant.id == uuid.UUID(mango["id"]), cost=None)
    longer = await _call(client, "GET", owner, f"reports/losses?from={day}")
    assert longer["current"]["cost"] == "10.00" and longer["current"]["units_without_cost"] == "4.000"


async def test_who_may_see_it(client: AsyncClient) -> None:
    s = await _shop(client)
    owner = s["owner"]
    await _adjust(client, s, "mango", "damaged", "1")
    cashier = await add_user(client, owner, Role.Cashier)
    await _call(client, "GET", cashier, "reports/losses", None, 403)
    role = next(r for r in await _call(client, "GET", owner, "team/roles") if r["name"] == "Cashier")
    more = [*role["permissions"], "reports.view"]
    await _call(client, "PATCH", owner, f"team/roles/{role['id']}", {"permissions": more})
    r = await _call(client, "GET", cashier, "reports/losses")
    assert r["show_cost"] is False and '"cost": "' not in str(r).replace("'", '"')
    assert r["current"]["units_without_cost"] is None and r["current"]["retail"] == "20.00"

    other = await register(
        client,
        business_name="Other Shop",
        username="other.owner",
        email="other@example.com",
        phone="+12125550177",
    )
    for path in ("reports/losses", f"reports/losses?branch_id={s['main']['id']}"):
        assert (await _call(client, "GET", other, path))["current"]["times"] == 0
