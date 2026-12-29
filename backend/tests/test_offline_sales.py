"""Cash sales made while the internet was down, sent afterwards."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import update

from app.core.database import SessionLocal
from app.modules.registers.models import DrawerSession, Register
from tests.test_auth import register
from tests.test_offline import _device, _get
from tests.test_registers import _call
from tests.test_sales import _stock
from tests.test_stock_ops import _shop
from tests.test_team import add, me, roles_by_name

URL = "/api/v1/register/offline/sales"


async def _send(client: AsyncClient, device: str, *sales: dict[str, Any], code: int = 200) -> list[Any]:
    r = await client.post(URL, json={"sales": list(sales)}, headers={"X-Register-Token": device})
    assert r.status_code == code, r.text
    return list(r.json()["results"]) if code == 200 else []


async def _ready(client: AsyncClient) -> dict[str, Any]:
    """A shop with 10% tax, Sam the cashier, and a register paired yesterday with a drawer started then."""
    s: dict[str, Any] = await _shop(client)
    owner, main = s["owner"], s["main"]
    await _call(client, "POST", owner, "taxes", {"name": "Sales tax", "rate": "10"}, 201)
    roles = await roles_by_name(client, owner)
    sam = await add(client, owner, username="sam", name="Sam", role_id=roles["Cashier"]["id"], pin="1111")
    device = await _device(client, owner, main["id"])
    await _call(client, "POST", owner, "register/drawer/start", {"opening_cash": "100"}, 200, device)
    before = datetime.now(UTC) - timedelta(days=5)
    async with SessionLocal() as session:
        await session.execute(update(Register).values(created_at=before))
        await session.execute(update(DrawerSession).values(opened_at=before))
        await session.commit()
    data = await _get(client, device)
    here = {k: data["data"][k] for k in ("register_id", "branch_id")}
    return s | {"device": device, "sam": sam, "here": here}


def _sale(s: dict[str, Any], receipt: str = "C1-000001", **more: Any) -> dict[str, Any]:
    """Two mangos at $20 with 10% tax, an hour ago."""
    line = {"variant_id": s["mango"]["id"], "product_name": "Geek Bar", "variant_name": "Mango"}
    line |= {"quantity": "2", "unit_price": "20.00", "tax": "4.00"}
    sale = {
        "id": str(uuid.uuid4()),
        "receipt": receipt,
        "sold_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
        "user_id": s["sam"]["id"],
        "lines": [line],
        "taxes": [{"name": "Sales tax", "amount": "4.00"}],
        "total": "44.00",
        "tendered": "50.00",
        "age_check": "scanned",
    }
    return sale | s["here"] | more


async def test_a_sale_made_offline_is_kept_once(client: AsyncClient) -> None:
    s = await _ready(client)
    owner, device = s["owner"], s["device"]
    first = await _get(client, device)
    assert first["receipt_prefix"] == "C1-" and first["next_receipt"] == 1
    sale = _sale(s)

    [saved] = await _send(client, device, sale)
    assert saved["status"] == "saved" and saved["code"] == "S-00001" and saved["review"] == []
    # The answer was lost and it is sent again, with a new one.
    again, new = await _send(client, device, sale, _sale(s, "C1-000002"))
    assert (again["status"], again["code"]) == ("already", "S-00001")
    assert (new["status"], new["code"]) == ("saved", "S-00002")
    assert (await _get(client, device))["next_receipt"] == 3

    seen = await _call(client, "GET", owner, f"sales/{sale['id']}")
    assert seen["offline_code"] == "C1-000001" and seen["cashier"] == "Sam" and seen["age_check"] == "scanned"
    assert seen["total"] == "44.00" and seen["tax"] == "4.00" and seen["payments"][0]["change"] == "6.00"
    sold_at = datetime.fromisoformat(seen["created_at"])
    assert abs(sold_at - datetime.fromisoformat(sale["sold_at"])) < timedelta(seconds=1)
    # Stock and the drawer: two sales of two.
    assert (await _stock(client, owner, s["main"]["id"]))["Mango"] == "6.000"
    here = await _call(client, "GET", owner, "register", device=device)
    assert here["device"]["drawer"]["expected_cash"] == "188.00"
    # Found by the number on the customer's receipt, and it can come back like any sale.
    found = await _call(client, "GET", owner, "sales?search=c1-000001")
    assert [r["code"] for r in found["items"]] == ["S-00001"]
    back = {
        "lines": [{"line_id": seen["lines"][0]["id"], "quantity": "1"}],
        "payments": [{"method": "cash", "amount": "22.00"}],
    }
    await _call(client, "POST", owner, f"register/sales/{sale['id']}/return", back, 201, device)


async def test_the_same_sale_twice_at_once(client: AsyncClient) -> None:
    s = await _ready(client)
    sale = _sale(s)
    both = await asyncio.gather(_send(client, s["device"], sale), _send(client, s["device"], sale))
    assert {r["status"] for [r] in both} <= {"saved", "already", "retry"}
    assert (await _call(client, "GET", s["owner"], "sales"))["total"] == 1


async def test_what_does_not_fit_is_kept_with_a_note(client: AsyncClient) -> None:
    s = await _ready(client)
    owner, device = s["owner"], s["device"]
    # The price went up after the device last asked, and 10 in stock are not enough.
    line = _sale(s)["lines"][0] | {"quantity": "12", "unit_price": "19.00", "tax": "22.80"}
    cheap = _sale(s, lines=[line], total="250.80", tendered=None)
    by_hand = _sale(s, "C1-000002", age_check=None, hand_discount={"kind": "amount", "value": "10"})
    by_hand |= {"lines": [_sale(s)["lines"][0] | {"discount": "10.00", "tax": "3.00"}], "total": "33.00"}
    old = _sale(s, "C1-000003", sold_at=(datetime.now(UTC) - timedelta(days=4)).isoformat())
    future = _sale(s, "C1-000004", sold_at=(datetime.now(UTC) + timedelta(days=9)).isoformat())
    results = await _send(client, device, cheap, by_hand, old, future)
    assert [r["status"] for r in results] == ["saved"] * 4
    assert [r["review"] for r in results] == [
        ["other_total"],
        ["discount", "no_age_check"],
        ["late"],
        ["wrong_clock"],
    ]
    assert (await _stock(client, owner, s["main"]["id"]))["Mango"] == "-8.000"
    seen = await _call(client, "GET", owner, f"sales/{cheap['id']}")
    assert seen["total"] == "250.80" and "$264.00" in seen["review"][0]["message"]

    # The item was deleted, and Sam doesn't work here any more.
    await _call(client, "DELETE", owner, f"products/{s['product']['id']}", code=204)
    await _call(client, "PATCH", owner, f"team/users/{s['sam']['id']}", {"is_active": False})
    last = _sale(s, "C1-000005")
    [kept] = await _send(client, device, last)
    assert kept["status"] == "saved" and kept["review"] == ["not_allowed", "not_as_here"]
    seen = await _call(client, "GET", owner, f"sales/{last['id']}")
    assert seen["lines"][0]["product_name"] == "Geek Bar" and seen["lines"][0]["variant_id"] is None


async def test_offers_as_they_were_when_it_was_sold(client: AsyncClient) -> None:
    s = await _ready(client)
    today = datetime.now(UTC) - timedelta(days=2)
    offer = {"name": "10% off", "kind": "percent", "value": "10", "applies_to": "all"}
    offer |= {
        "ends_on": today.date().isoformat(),
        "starts_on": (today - timedelta(days=9)).date().isoformat(),
    }
    made = await _call(client, "POST", s["owner"], "offers", offer, 201)
    line = _sale(s)["lines"][0] | {"discount": "4.00", "tax": "3.60"}
    # Over now, but it was on then.
    sale = _sale(s, lines=[line], total="39.60", sold_at=(today - timedelta(hours=12)).isoformat())
    sale["offers"] = [{"offer_id": made["id"], "name": "10% off", "amount": "4.00"}]
    [kept] = await _send(client, s["device"], sale)
    assert kept["review"] == []
    seen = await _call(client, "GET", s["owner"], f"sales/{sale['id']}")
    assert seen["offers"] == [{"name": "10% off", "amount": "4.00"}]


async def test_a_drawer_that_was_counted_gets_the_cash_that_was_in_it(client: AsyncClient) -> None:
    s = await _ready(client)
    owner, device = s["owner"], s["device"]
    # $100 to start and $44 from a sale the server didn't know of yet.
    ended = await _call(client, "POST", owner, "register/drawer/end", {"counted_cash": "144"}, 200, device)
    assert ended["difference"] == "44.00"
    [kept] = await _send(client, device, _sale(s))
    assert kept["review"] == ["drawer_ended"]
    drawer = await _call(client, "GET", owner, f"drawers/{ended['id']}")
    assert drawer["expected_cash"] == "144.00" and drawer["difference"] == "0.00"
    # No drawer at all: kept, and no drawer counts it.
    [loose] = await _send(client, device, _sale(s, "C1-000002", sold_at=datetime.now(UTC).isoformat()))
    assert loose["status"] == "saved" and loose["review"] == ["no_drawer"]


async def test_refused_sales_do_not_stop_the_others(client: AsyncClient) -> None:
    s = await _ready(client)
    owner, device = s["owner"], s["device"]
    wrong = _sale(s, total="40.00")
    short = _sale(s, tendered="10.00")
    good = _sale(s)
    results = await _send(client, device, wrong, short, good)
    assert [r["status"] for r in results] == ["refused", "refused", "saved"]
    assert results[0]["reason"] == "wrong_total" and results[0]["message"]
    assert (await _call(client, "GET", owner, "sales"))["total"] == 1
    assert (await _stock(client, owner, s["main"]["id"]))["Mango"] == "8.000"

    # Another shop's device can't send or see it.
    other = await register(
        client, username="other", business_name="Other Shop", email="other@example.com", phone="2025550199"
    )
    branch = (await _call(client, "GET", other, "branches"))[0]
    theirs = await _device(client, other, branch["id"])
    stolen = await _send(client, theirs, good, _sale(s))
    assert [r["reason"] for r in stolen] == ["bad_id", "other_shop"] and not any(r["code"] for r in stolen)
    assert (await me(client, other))["id"] and (await _call(client, "GET", other, "sales"))["total"] == 0

    await _send(client, device, *[good, good], code=422)
    assert (await client.post(URL, json={"sales": [good]})).status_code == 409


async def test_each_register_has_its_own_receipt_numbers(client: AsyncClient) -> None:
    s = await _ready(client)
    second = await _device(client, s["owner"], s["main"]["id"], "Back")
    assert (await _get(client, second))["receipt_prefix"] == "C2-"
    assert (await _get(client, s["device"]))["receipt_prefix"] == "C1-"

    # A device that is another register now sends what it sold before; also when that one was deleted.
    moved = _sale(s)
    gone = _sale(s, "C9-000001", register_id=str(uuid.uuid4()))
    one, two = await _send(client, second, moved, gone)
    assert one["status"] == two["status"] == "saved"
    assert one["review"] == ["other_register"] and "other_register" in two["review"]
    names = [
        (await _call(client, "GET", s["owner"], f"sales/{x['id']}"))["register_name"] for x in (moved, gone)
    ]
    assert names == ["Front", "Back"]
