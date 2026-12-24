"""Shop sales report: gross, discounts, returns, net, tax, payments, items, categories, staff, permissions."""

from datetime import date, timedelta

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_business import add_user
from tests.test_registers import _call
from tests.test_stock_ops import _shop


async def test_sales_report(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango, mint = s["owner"], s["main"], s["mango"], s["mint"]
    await _call(client, "POST", owner, "taxes", {"name": "NY sales tax", "rate": "10"}, 201)
    front = await _call(client, "POST", owner, "registers", {"name": "Front", "branch_id": main["id"]}, 201)
    cashier = await add_user(client, owner, Role.Cashier)
    device = (await _call(client, "POST", cashier, "registers/pair", {"code": front["pair_code"]}))[
        "device_token"
    ]
    await _call(client, "POST", cashier, "register/drawer/start", {"opening_cash": "100"}, device=device)
    age = {"method": "entered", "birth_date": "1990-01-01"}

    # Cashier: 2 mango + 1 mint, cash. Owner: 1 mint with $5 off, card.
    first = {
        "lines": [{"variant_id": mango["id"], "quantity": "2"}, {"variant_id": mint["id"], "quantity": "1"}],
        "payments": [{"method": "cash", "amount": "66.00", "tendered": "70"}],
        "age": age,
    }
    sale = await _call(client, "POST", cashier, "register/sales", first, 201, device)
    second = {
        "lines": [{"variant_id": mint["id"], "quantity": "1", "discount": {"kind": "amount", "value": "5"}}],
        "payments": [{"method": "card", "amount": "16.50"}],
        "age": age,
    }
    await _call(client, "POST", owner, "register/sales", second, 201, device)
    # One mango comes back to the shelf: $20 + $2 tax in cash.
    line = next(x for x in sale["lines"] if x["variant_name"] == "Mango")
    back = {
        "lines": [{"line_id": line["id"], "quantity": "1"}],
        "payments": [{"method": "cash", "amount": "22.00"}],
    }
    await _call(client, "POST", owner, f"register/sales/{sale['id']}/return", back, 201, device)

    r = await _call(client, "GET", owner, "reports/sales")
    c = r["current"]
    assert c["gross"] == "80.00" and c["discounts"] == "5.00" and c["returns"] == "20.00"
    assert c["net"] == "55.00" and c["tax"] == "5.50" and c["collected"] == "60.50"
    assert c["sales_count"] == 2 and c["returns_count"] == 1 and c["items_sold"] == "4.000"
    assert c["average_sale"] == "37.50"
    # Cost: 4 sold at $10, one back on the shelf.
    assert c["cost"] == "30.00" and c["profit"] == "25.00" and c["margin"] == "45.5"
    assert c["without_cost"] == "0.00"
    assert r["show_cost"] and r["previous"]["net"] == "0.00"
    assert sum(float(p["net"]) for p in r["points"]) == 55.0

    pays = {p["name"]: p for p in r["payments"]}
    assert pays["Cash"]["taken"] == "66.00" and pays["Cash"]["refunded"] == "22.00"
    assert pays["Cash"]["net"] == "44.00" and pays["Card"]["net"] == "16.50"
    assert r["taxes"] == [{"name": "NY sales tax", "amount": "7.50"}] and r["tax_refunded"] == "2.00"

    items = {i["name"]: i for i in r["items"]}
    assert items["Geek Bar · Mint"]["sold"] == "2.000" and items["Geek Bar · Mint"]["net"] == "35.00"
    assert items["Geek Bar · Mango"]["returned"] == "1.000" and items["Geek Bar · Mango"]["net"] == "20.00"
    assert r["categories"][0]["name"] == "Disposables" and r["categories"][0]["net"] == "55.00"
    staff = {x["name"]: x for x in r["staff"]}
    assert staff["Cashier One"]["net"] == "60.00" and staff["Cashier One"]["sales_count"] == 1
    assert r["locations"][0]["name"] == main["name"] and len(r["locations"]) == 1

    # Busy times: the weekday it happened on, and each weekday counted once a week or more.
    today = date.fromisoformat(r["end"])
    busy = [d for d in r["weekdays"] if d["net"] != "0.00"]
    assert [(d["weekday"], d["net"], d["sales_count"]) for d in busy] == [(today.weekday(), "55.00", 2)]
    assert len(r["weekdays"]) == 7 and sum(d["days"] for d in r["weekdays"]) == 30
    # Each day is set against the same day one period earlier.
    for skip, before in ((1, ["0.00", "55.00"]), (2, ["55.00", "0.00"])):
        first = today + timedelta(days=skip)
        path = f"reports/sales?from={first}&to={first + timedelta(days=1)}"
        later = await _call(client, "GET", owner, path)
        assert later["previous"]["net"] == "55.00" and later["current"]["net"] == "0.00"
        assert [p["before"] for p in later["points"]] == before

    # Another location: nothing there.
    other = await _call(client, "GET", owner, f"reports/sales?branch_id={s['uptown']['id']}")
    assert other["current"]["net"] == "0.00" and other["items"] == []
    # A day before anything happened.
    empty = await _call(client, "GET", owner, "reports/sales?from=2001-01-01&to=2001-01-02")
    assert empty["current"]["sales_count"] == 0
    await _call(client, "GET", owner, "reports/sales?from=2026-02-01&to=2026-01-01", code=422)

    # Cashiers can't see reports; a manager can, without cost unless allowed.
    await _call(client, "GET", cashier, "reports/sales", code=403)
    manager = await add_user(client, owner, Role.Manager)
    seen = await _call(client, "GET", manager, "reports/sales")
    assert seen["current"]["net"] == "55.00"

    # The dashboard shows the same money, and not to cashiers.
    board = await _call(client, "GET", owner, "dashboard")
    assert board["current"]["net_sales"] == "55.00" and board["current"]["sales_count"] == 2
    assert board["current"]["average_sale"] == "37.50"
    assert sum(float(p["net_sales"]) for p in board["points"]) == 55.0
    assert board["previous"]["net_sales"] == "0.00"
    hidden = await _call(client, "GET", cashier, "dashboard")
    assert hidden["current"]["net_sales"] is None and hidden["points"][0]["net_sales"] is None
