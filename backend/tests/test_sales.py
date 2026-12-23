"""Sales on a register: prices, tax (sales and excise), ID check, cash and change, stock, drawer, returns."""

from typing import Any

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_business import add_user
from tests.test_registers import _call
from tests.test_stock_ops import _shop


async def _stock(client: AsyncClient, who: dict[str, str], branch_id: str) -> dict[str, str]:
    page = await _call(client, "GET", who, f"inventory?branch_id={branch_id}")
    return {row["variant_name"]: row["on_hand"] for row in page["items"]}


async def test_sale_and_return(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango, mint = s["owner"], s["main"], s["mango"], s["mint"]
    await _call(client, "POST", owner, "taxes", {"name": "NY sales tax", "rate": "8.875"}, 201)
    excise = {"name": "Vape excise", "kind": "excise", "rate_type": "per_unit", "rate": "0.50"}
    await _call(client, "POST", owner, "taxes", excise, 201)

    front = await _call(client, "POST", owner, "registers", {"name": "Front", "branch_id": main["id"]}, 201)
    cashier = await add_user(client, owner, Role.Cashier)
    device = (await _call(client, "POST", cashier, "registers/pair", {"code": front["pair_code"]}))[
        "device_token"
    ]

    cart: dict[str, Any] = {
        "lines": [{"variant_id": mango["id"], "quantity": "2"}, {"variant_id": mint["id"], "quantity": "1"}]
    }
    await _call(client, "POST", cashier, "register/quote", cart, 409)  # not a register
    q = await _call(client, "POST", cashier, "register/quote", cart, device=device)
    # 8.875% of $40 = 3.55 and of $20 = 1.78; excise 50c x 3.
    assert q["subtotal"] == "60.00" and q["tax"] == "6.83" and q["total"] == "66.83"
    assert {t["name"]: t["amount"] for t in q["taxes"]} == {"NY sales tax": "5.33", "Vape excise": "1.50"}
    assert q["needs_age_check"] and q["minimum_age"] == 21 and q["cash_total"] == "66.83"

    pay = {"method": "cash", "amount": "66.83", "tendered": "70"}
    body = cart | {"payments": [pay]}
    await _call(client, "POST", cashier, "register/sales", body, 428, device)  # ID check
    young = body | {"age": {"method": "entered", "birth_date": "2015-01-01"}}
    await _call(client, "POST", cashier, "register/sales", young, 422, device)
    scanned = body | {
        "age": {"method": "scanned", "license": "@ANSI 636001090002DL00410278ZN03190008DLDBB01151990DBA"}
    }
    await _call(client, "POST", cashier, "register/sales", scanned, 409, device)  # drawer not started

    await _call(client, "POST", cashier, "register/drawer/start", {"opening_cash": "100"}, device=device)
    wrong = scanned | {"payments": [{"method": "cash", "amount": "60"}]}
    await _call(client, "POST", cashier, "register/sales", wrong, 422, device)
    sale = await _call(client, "POST", cashier, "register/sales", scanned, 201, device)
    assert sale["code"] == "S-00001" and sale["total"] == "66.83" and sale["age_check"] == "scanned"
    assert sale["payments"][0]["change"] == "3.17" and sale["cashier"] == "Cashier One"
    assert sale["lines"][0]["cost"] is None  # cashiers don't see costs
    assert (await _stock(client, owner, main["id"]))["Mango"] == "8.000"
    here = await _call(client, "GET", cashier, "register", device=device)
    assert here["device"]["drawer"]["expected_cash"] == "166.83"

    # A discount needs a manager; the owner can give one.
    discounted = scanned | {
        "discount": {"kind": "percent", "value": "10"},
        "payments": [{"method": "card", "amount": "1"}],
    }
    denied = await client.post(
        "/api/v1/register/sales",
        json=discounted,
        headers={"Authorization": f"Bearer {cashier['access_token']}", "X-Register-Token": device},
    )
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "approval_needed"
    q = await _call(
        client,
        "POST",
        owner,
        "register/quote",
        cart | {"discount": {"kind": "percent", "value": "10"}},
        device=device,
    )
    assert q["discount"] == "6.00" and q["total"] == "60.30"

    # Return one mango: what was paid for it, tax included, back in cash; it goes back on the shelf.
    line = next(x for x in sale["lines"] if x["variant_name"] == "Mango")
    back = {
        "lines": [{"line_id": line["id"], "quantity": "1"}],
        "payments": [{"method": "cash", "amount": "22.28"}],
    }
    await _call(client, "POST", cashier, f"register/sales/{sale['id']}/return", back, 403, device)
    too_many = back | {"lines": [{"line_id": line["id"], "quantity": "3"}]}
    await _call(client, "POST", owner, f"register/sales/{sale['id']}/return", too_many, 422, device)
    ret = await _call(client, "POST", owner, f"register/sales/{sale['id']}/return", back, 201, device)
    assert ret["kind"] == "return" and ret["code"] == "R-00001" and ret["total"] == "22.28"
    assert ret["original_code"] == "S-00001"
    assert (await _stock(client, owner, main["id"]))["Mango"] == "9.000"
    again = await _call(client, "GET", owner, f"sales/{sale['id']}")
    assert again["returns"] == ["R-00001"] and again["lines"][0]["returned"] == "1.000"
    assert again["lines"][0]["cost"] == "10.00"
    here = await _call(client, "GET", cashier, "register", device=device)
    assert here["device"]["drawer"]["expected_cash"] == "144.55"

    # History: the owner sees everything; a cashier only their own sales.
    page = await _call(client, "GET", owner, "sales")
    assert page["total"] == 2 and page["count_sales"] == 1 and page["net"] == "44.55"
    assert page["items"][0]["code"] == "R-00001" and page["items"][1]["has_returns"]
    mine = await _call(client, "GET", cashier, "sales")
    assert [r["code"] for r in mine["items"]] == ["S-00001"]
    await _call(client, "GET", cashier, f"sales/{ret['id']}", code=403)
    found = await _call(client, "GET", owner, "sales?search=s-00001")
    assert found["total"] == 1

    # Cash rounding to the nickel when it's all cash.
    await _call(client, "PUT", owner, "settings/payments", {"cash_rounding": "nickel"})
    q = await _call(client, "POST", cashier, "register/quote", cart, device=device)
    assert q["total"] == "66.83" and q["cash_total"] == "66.85"

    ended = await _call(
        client, "POST", cashier, "register/drawer/end", {"counted_cash": "144.55"}, device=device
    )
    assert ended["cash_sales"] == "44.55" and ended["difference"] == "0.00"


async def test_quick_items(client: AsyncClient) -> None:
    """Sell screen buttons: best sellers at this location first, then other items it sells."""
    s = await _shop(client)
    owner, main, uptown, mint = s["owner"], s["main"], s["uptown"], s["mint"]

    async def pair(name: str, branch: str) -> str:
        reg = await _call(client, "POST", owner, "registers", {"name": name, "branch_id": branch}, 201)
        paired = await _call(client, "POST", owner, "registers/pair", {"code": reg["pair_code"]})
        return str(paired["device_token"])

    front, other = await pair("Front", main["id"]), await pair("Uptown till", uptown["id"])
    lighter = await _call(
        client, "POST", owner, "products", {"name": "Lighter", "variants": [{"price": "2.00"}]}, 201
    )

    await _call(client, "GET", owner, "register/quick-items", code=409)  # not a register
    # Nothing sold yet: one button per product, by name.
    new = await _call(client, "GET", owner, "register/quick-items", device=front)
    assert [i["product_name"] for i in new] == ["Geek Bar", "Lighter"]

    sale = {
        "lines": [{"variant_id": mint["id"], "quantity": "2"}],
        "payments": [{"method": "card", "amount": "40.00"}],
        "age": {"method": "entered", "birth_date": "1990-01-01"},
    }
    sold = await _call(client, "POST", owner, "register/sales", sale, 201, front)
    best = await _call(client, "GET", owner, "register/quick-items", device=front)
    assert [(i["product_name"], i["variant_name"]) for i in best] == [("Geek Bar", "Mint"), ("Lighter", "")]
    assert best[0]["variant_id"] == mint["id"] and best[0]["price"] == "20.00"
    # Another location has its own best sellers.
    there = await _call(client, "GET", owner, "register/quick-items", device=other)
    assert there[0]["variant_name"] != "Mint"

    # Sold only Uptown: a button there, not here.
    only = {
        "name": "Ashtray",
        "variants": [{"price": "9.00"}],
        "all_locations": False,
        "branch_ids": [uptown["id"]],
    }
    ashtray = await _call(client, "POST", owner, "products", only, 201)
    here = await _call(client, "GET", owner, "register/quick-items", device=front)
    there = await _call(client, "GET", owner, "register/quick-items", device=other)
    assert "Ashtray" not in [i["product_name"] for i in here]
    assert "Ashtray" in [i["product_name"] for i in there]
    await _call(client, "DELETE", owner, f"products/{ashtray['id']}", code=204)

    # Given back: not a best seller. Switched off: not shown.
    back = {
        "lines": [{"line_id": sold["lines"][0]["id"], "quantity": "2"}],
        "payments": [{"method": "card", "amount": "40.00"}],
    }
    await _call(client, "POST", owner, f"register/sales/{sold['id']}/return", back, 201, front)
    again = await _call(client, "GET", owner, "register/quick-items", device=front)
    assert again[0]["variant_name"] != "Mint"
    await _call(client, "DELETE", owner, f"products/{lighter['id']}", code=204)
    left = await _call(client, "GET", owner, "register/quick-items", device=front)
    assert [i["product_name"] for i in left] == ["Geek Bar"]
