"""Automatic discounts: which one wins, days and hours, who may change them, and the sale and receipt."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from app.modules.auth.models import Role
from app.modules.offers.engine import Item, apply, runs_at
from app.modules.offers.models import Offer
from tests.test_business import add_user
from tests.test_registers import _call
from tests.test_stock_ops import _shop


def _offer(kind: str, value: str, buy: int = 1, get: int = 0, **more: Any) -> Offer:
    base: dict[str, Any] = {"is_active": True, "days": []}
    return Offer(kind=kind, value=Decimal(value), buy_qty=buy, get_qty=get, **(base | more))


def _off(items: list[tuple[str, str]], *offers: Offer) -> dict[tuple[int, int], str]:
    every = set(range(len(offers)))
    found = apply([Item(Decimal(p), Decimal(q), every) for p, q in items], offers)
    return {key: str(amount) for key, amount in found.items()}


def test_which_offer_wins() -> None:
    two_for_30 = _offer("bundle", "30", 2)
    ten = _offer("percent", "10")
    # One item isn't a deal; two are; the third gets the 10%.
    assert _off([("20", "1")], two_for_30) == {}
    assert _off([("20", "3")], two_for_30) == {(0, 0): "10.00"}
    assert _off([("20", "3")], two_for_30, ten) == {(0, 0): "10.00", (0, 1): "2.00"}
    assert _off([("20", "5")], two_for_30) == {(0, 0): "20.00"}
    # A better offer beats the bundle, and items never get two.
    assert _off([("20", "2")], two_for_30, _offer("percent", "50")) == {(0, 1): "20.00"}
    # A mix of items, shared by price: 20 + 15 for 30.
    assert _off([("20", "1"), ("15", "1")], two_for_30) == {(0, 0): "2.86", (1, 0): "2.14"}
    # Never a deal that costs more.
    assert _off([("10", "2")], two_for_30) == {}
    # Buy 2 get 1 free: the cheapest is the free one, shared so a return pays back what was paid.
    b2g1 = _offer("buy_get", "100", 2, 1)
    assert _off([("20", "2"), ("10", "1")], b2g1) == {(0, 0): "8.00", (1, 0): "2.00"}
    assert _off([("5", "2")], b2g1) == {}
    assert _off([("5", "7")], b2g1) == {(0, 0): "10.00"}
    assert _off([("20", "2")], _offer("buy_get", "50", 1, 1)) == {(0, 0): "10.00"}
    # $ off never goes below zero; part of a pound counts for percents, not for deals.
    assert _off([("3", "2")], _offer("amount", "5")) == {(0, 0): "6.00"}
    assert _off([("20", "1.5")], two_for_30, ten) == {(0, 1): "3.00"}


def test_days_and_hours() -> None:
    friday = datetime(2026, 12, 25, 17, 0)
    assert runs_at(_offer("percent", "10"), friday)
    assert not runs_at(_offer("percent", "10", is_active=False), friday)
    assert runs_at(_offer("percent", "10", starts_on=date(2026, 12, 25), ends_on=date(2026, 12, 25)), friday)
    assert not runs_at(_offer("percent", "10", ends_on=date(2026, 12, 24)), friday)
    assert not runs_at(_offer("percent", "10", starts_on=date(2026, 12, 26)), friday)
    assert runs_at(_offer("percent", "10", days=[4]), friday)
    assert not runs_at(_offer("percent", "10", days=[0, 5]), friday)
    happy = _offer("percent", "10", from_time="16:00", to_time="18:00")
    assert runs_at(happy, friday) and not runs_at(happy, friday.replace(hour=18))
    # Friday 10 PM to 2 AM runs into Saturday morning, not Friday morning.
    late = _offer("percent", "10", days=[4], from_time="22:00", to_time="02:00")
    assert runs_at(late, friday.replace(hour=23))
    assert runs_at(late, friday.replace(hour=1) + timedelta(days=1))
    assert not runs_at(late, friday.replace(hour=1)) and not runs_at(late, friday)


async def test_offers_on_a_sale(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, uptown, mango, mint = s["owner"], s["main"], s["uptown"], s["mango"], s["mint"]
    cashier = await add_user(client, owner, Role.Cashier)

    async def pair(name: str, branch: str) -> str:
        reg = await _call(client, "POST", owner, "registers", {"name": name, "branch_id": branch}, 201)
        paired = await _call(client, "POST", owner, "registers/pair", {"code": reg["pair_code"]})
        return str(paired["device_token"])

    front, other = await pair("Front", main["id"]), await pair("Uptown till", uptown["id"])
    deal = {
        "name": "2 for $30",
        "kind": "bundle",
        "value": "30",
        "buy_qty": 2,
        "applies_to": "categories",
        "target_ids": [s["category"]["id"]],
        "branch_ids": [main["id"]],
    }
    await _call(client, "POST", cashier, "offers", deal, 403)
    made = await _call(client, "POST", owner, "offers", deal, 201)
    assert made["status"] == "on" and made["locations"] == [main["name"]] and made["sales"] == 0
    assert [t["name"] for t in made["targets"]] == ["Disposables"]
    await _call(client, "POST", owner, "offers", deal | {"name": "2 FOR $30"}, 409)
    for bad in (
        {"buy_qty": 1},
        {"target_ids": []},
        {"branch_ids": []},
        {"kind": "percent", "value": "120"},
        {"kind": "buy_get", "value": "100"},
        {"from_time": "10:00"},
        {"starts_on": "2026-02-02", "ends_on": "2026-02-01"},
    ):
        await _call(client, "POST", owner, "offers", deal | {"name": "Bad"} | bad, 422)
    lost = deal | {"name": "Lost", "target_ids": [mango["id"]]}
    await _call(client, "POST", owner, "offers", lost, 404)

    cart: dict[str, Any] = {
        "lines": [{"variant_id": mango["id"], "quantity": "2"}, {"variant_id": mint["id"], "quantity": "1"}]
    }
    q = await _call(client, "POST", cashier, "register/quote", cart, device=front)
    assert q["discount"] == "10.00" and q["total"] == "50.00"
    assert q["offers"] == [{"name": "2 for $30", "amount": "10.00"}]
    assert q["lines"][0]["offers"] == ["2 for $30"] and q["lines"][1]["offers"] == []
    # Only at its location.
    q = await _call(client, "POST", cashier, "register/quote", cart, device=other)
    assert q["offers"] == [] and q["total"] == "60.00"
    # A discount by hand takes the line out of the offer.
    hand = {
        "lines": [
            {"variant_id": mango["id"], "quantity": "2", "discount": {"kind": "amount", "value": "1"}},
            {"variant_id": mint["id"], "quantity": "1"},
        ]
    }
    q = await _call(client, "POST", owner, "register/quote", hand, device=front)
    assert q["offers"] == [] and q["discount"] == "1.00"

    # A cashier rings it up with no manager; the sale and receipt keep the offer's name.
    pay = {
        "payments": [{"method": "card", "amount": "50.00"}],
        "age": {"method": "entered", "birth_date": "1990-01-01"},
    }
    sale = await _call(client, "POST", cashier, "register/sales", cart | pay, 201, front)
    assert sale["approved_by"] is None and sale["discount"] == "10.00"
    assert sale["offers"] == [{"name": "2 for $30", "amount": "10.00"}]
    listed = (await _call(client, "GET", owner, "offers"))[0]
    assert listed["sales"] == 1 and listed["saved"] == "10.00"
    # One of the two comes back: $15, what was paid for it.
    line = sale["lines"][0]
    back = {
        "lines": [{"line_id": line["id"], "quantity": "1"}],
        "payments": [{"method": "card", "amount": "15.00"}],
    }
    ret = await _call(client, "POST", owner, f"register/sales/{sale['id']}/return", back, 201, front)
    assert ret["total"] == "15.00" and ret["offers"] == []

    # Off: no discount. Deleted: old sales keep it.
    off = await _call(client, "PATCH", owner, f"offers/{made['id']}", deal | {"is_active": False})
    assert off["status"] == "off"
    q = await _call(client, "POST", cashier, "register/quote", cart, device=front)
    assert q["total"] == "60.00"
    await _call(client, "DELETE", owner, f"offers/{made['id']}", code=204)
    assert await _call(client, "GET", owner, "offers") == []
    kept = await _call(client, "GET", owner, f"sales/{sale['id']}")
    assert kept["offers"] == [{"name": "2 for $30", "amount": "10.00"}]


@pytest.mark.parametrize("applies_to", ["all", "products"])
async def test_offer_covers_products(client: AsyncClient, applies_to: str) -> None:
    s = await _shop(client)
    owner, main = s["owner"], s["main"]
    reg = await _call(client, "POST", owner, "registers", {"name": "Front", "branch_id": main["id"]}, 201)
    device = (await _call(client, "POST", owner, "registers/pair", {"code": reg["pair_code"]}))[
        "device_token"
    ]
    lighter = {"name": "Lighter", "variants": [{"price": "2.00"}]}
    lighter = await _call(client, "POST", owner, "products", lighter, 201)
    offer = {"name": "10% off", "kind": "percent", "value": "10", "applies_to": applies_to}
    offer |= {"target_ids": [s["product"]["id"]] if applies_to == "products" else []}
    await _call(client, "POST", owner, "offers", offer, 201)
    ids = [s["mango"]["id"], lighter["variants"][0]["id"]]  # type: ignore[index]
    cart: dict[str, Any] = {"lines": [{"variant_id": i, "quantity": "1"} for i in ids]}
    q = await _call(client, "POST", owner, "register/quote", cart, device=device)
    assert q["discount"] == ("2.20" if applies_to == "all" else "2.00")
    # A wholesale customer has their own prices: no offers.
    wholesale = await _call(client, "POST", owner, "price-lists", {"name": "Wholesale"}, 201)
    person = {"first_name": "Sam", "price_list_id": wholesale["id"]}
    buyer = await _call(client, "POST", owner, "customers", person, 201)
    q = await _call(
        client, "POST", owner, "register/quote", cart | {"customer_id": buyer["id"]}, device=device
    )
    assert q["discount"] == "0.00" or q["discount"] == "0"
