"""Add-ons (paid extras on the plan) and reward points."""

from decimal import Decimal
from typing import Any

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_admin import admin_headers
from tests.test_business import add_user
from tests.test_registers import _call
from tests.test_stock_ops import _shop

ADMIN = "/api/v1/admin"


async def _admin(
    client: AsyncClient, headers: dict[str, str], method: str, path: str, body: Any = None
) -> Any:
    response = await client.request(method, f"{ADMIN}/{path}", headers=headers, json=body)
    assert response.status_code in (200, 201), response.text
    return response.json()


def _by_code(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {a["code"]: a for a in items}


async def test_addons_switch_gate_and_invoice(client: AsyncClient) -> None:
    s = await _shop(client)
    owner = s["owner"]
    business_id = (await _call(client, "GET", owner, "business"))["id"]

    # The free trial has every add-on.
    trial = _by_code(await _call(client, "GET", owner, "addons"))
    assert set(trial) == {"rewards", "tips", "card_machines"}
    assert all(a["usable"] and a["in_trial"] and not a["is_on"] for a in trial.values())

    admin = await admin_headers(client)
    await _admin(client, admin, "PATCH", f"businesses/{business_id}/subscription", {"status": "active"})
    paying = _by_code(await _call(client, "GET", owner, "addons"))
    assert not any(a["usable"] for a in paying.values())

    # Off: tips and reward settings are refused with a clear message.
    payments = (await _call(client, "GET", owner, "settings"))["payments"]
    payments["tips"]["enabled"] = True
    off = await _call(client, "PUT", owner, "settings/payments", payments, 402)
    assert off["error"]["code"] == "addon_required"
    await _call(client, "PUT", owner, "settings/rewards", {"reward_points": 50}, 402)

    # Only the owner turns add-ons on.
    manager = await add_user(client, owner, Role.Manager)
    await _call(client, "PUT", manager, "addons/tips", {"on": True}, 403)
    await _call(client, "PUT", owner, "addons/nope", {"on": True}, 404)
    await _call(client, "PUT", owner, "addons/tips", {"on": True})
    on = _by_code(await _call(client, "PUT", owner, "addons/rewards", {"on": True}))
    assert on["rewards"]["is_on"] and on["rewards"]["usable"] and on["rewards"]["started_at"]
    await _call(client, "PUT", owner, "settings/payments", payments)

    # The admin sets prices and can give one free.
    prices = _by_code(await _admin(client, admin, "GET", "addons"))
    assert prices["tips"]["shops"] == 1 and prices["tips"]["paying"] == 1
    await _admin(client, admin, "PATCH", "addons/tips", {"price_monthly_cents": 700})
    shop_view = _by_code(
        await _admin(
            client, admin, "PUT", f"addons/shops/{business_id}/card_machines", {"on": True, "free": True}
        )
    )
    assert shop_view["card_machines"]["free"] and shop_view["card_machines"]["usable"]

    # The invoice: plan + paid add-ons that are on (free ones are left out).
    plan = (await _call(client, "GET", owner, "subscription"))["plan"]
    invoice = await _admin(client, admin, "POST", "billing/invoices", {"business_id": business_id})
    assert invoice["amount_cents"] == plan["price_monthly_cents"] + 1000 + 700
    assert invoice["description"].startswith(f"{plan['name']} plan + Reward points + Tips, ")

    # Turned off: not usable, not billed next time.
    await _call(client, "PUT", owner, "addons/tips", {"on": False})
    assert not _by_code(await _call(client, "GET", owner, "addons"))["tips"]["usable"]


async def test_reward_points_earn_spend_return(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango = s["owner"], s["main"], s["mango"]
    front = await _call(client, "POST", owner, "registers", {"name": "Front", "branch_id": main["id"]}, 201)
    device = (await _call(client, "POST", owner, "registers/pair", {"code": front["pair_code"]}))[
        "device_token"
    ]
    rules = {"points_per_dollar": 2, "reward_points": 50, "reward_value": "5"}
    assert (await _call(client, "PUT", owner, "settings/rewards", rules))["rewards"]["reward_points"] == 50
    ann = await _call(client, "POST", owner, "customers", {"first_name": "Ann"}, 201)
    assert ann["points"] == 0
    age = {"method": "entered", "birth_date": "1990-01-01"}

    def cart(qty: str = "1", **extra: Any) -> dict[str, Any]:
        return {"lines": [{"variant_id": mango["id"], "quantity": qty}], "customer_id": ann["id"]} | extra

    # No customer: points don't show. With one: the quote shows what she'll earn.
    walk_in = await _call(client, "POST", owner, "register/quote", {"lines": cart()["lines"]}, device=device)
    assert walk_in["rewards_on"] is False and walk_in["points_earned"] == 0
    quote = await _call(client, "POST", owner, "register/quote", cart("2"), device=device)
    assert quote["rewards_on"] and quote["points_balance"] == 0 and quote["points_earned"] == 80

    sale = await _call(
        client,
        "POST",
        owner,
        "register/sales",
        cart("2", age=age, payments=[{"method": "card", "amount": quote["total"]}]),
        201,
        device,
    )
    assert sale["points_earned"] == 80 and sale["points_balance"] == 80

    # Spending: whole rewards only, not more than she has, not more than the sale.
    await _call(client, "POST", owner, "register/quote", cart(redeem_points=60), 422, device)
    await _call(client, "POST", owner, "register/quote", cart(redeem_points=100), 422, device)
    await _call(
        client,
        "POST",
        owner,
        "register/quote",
        {**cart(), "customer_id": None, "redeem_points": 50},
        422,
        device,
    )
    spend = await _call(client, "POST", owner, "register/quote", cart(redeem_points=50), device=device)
    assert spend["reward"] == "5.00" and spend["discount"] == "5.00" and spend["points_earned"] == 30
    paid = await _call(
        client,
        "POST",
        owner,
        "register/sales",
        cart(redeem_points=50, age=age, payments=[{"method": "cash", "amount": spend["total"]}]),
        code=409,
        device=device,
    )
    assert paid["error"]["code"] == "drawer_closed"
    used = await _call(
        client,
        "POST",
        owner,
        "register/sales",
        cart(redeem_points=50, age=age, payments=[{"method": "card", "amount": spend["total"]}]),
        201,
        device,
    )
    assert used["reward"] == "5.00" and used["points_used"] == 50 and used["points_balance"] == 60

    # Returning half of the first sale takes back half of its points.
    line = sale["lines"][0]
    ret = await _call(
        client,
        "POST",
        owner,
        f"register/sales/{sale['id']}/return",
        {
            "lines": [{"line_id": line["id"], "quantity": "1"}],
            "payments": [{"method": "card", "amount": "20.00"}],
        },
        201,
        device,
    )
    assert ret["points_earned"] == -40

    # History and a fix by hand (needs a note; can't go below zero).
    history = await _call(client, "GET", owner, f"customers/{ann['id']}/points")
    assert history["points"] == 20
    assert [e["kind"] for e in history["entries"]] == ["return", "earn", "spend", "earn"]
    await _call(client, "POST", owner, f"customers/{ann['id']}/points", {"points": -21, "note": "Fix"}, 422)
    fixed = await _call(
        client, "POST", owner, f"customers/{ann['id']}/points", {"points": 30, "note": "Birthday"}
    )
    assert fixed["points"] == 50 and fixed["rewards"] == 1 and fixed["value"] == "5.00"
    cashier = await add_user(client, owner, Role.Cashier)
    await _call(client, "POST", cashier, f"customers/{ann['id']}/points", {"points": 5, "note": "Hi"}, 403)
    assert (await _call(client, "GET", owner, f"customers/{ann['id']}"))["points"] == 50


async def test_prices_of_a_customer_and_their_groups(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango = s["owner"], s["main"], s["mango"]
    front = await _call(client, "POST", owner, "registers", {"name": "Front", "branch_id": main["id"]}, 201)
    paired = await _call(client, "POST", owner, "registers/pair", {"code": front["pair_code"]})
    lists = {}
    for name, percent in (("Own", "-10"), ("VIP", "-20"), ("Staff", "-30"), ("Store", "50")):
        row = await _call(client, "POST", owner, "price-lists", {"name": name}, 201)
        await _call(client, "POST", owner, f"price-lists/{row['id']}/fill", {"percent": percent})
        lists[name] = row["id"]
    groups = [
        await _call(client, "POST", owner, "customer-groups", {"name": n, "price_list_id": lists[n]}, 201)
        for n in ("VIP", "Staff")
    ]
    assert groups[0]["price_list"] == "VIP"
    ann = await _call(client, "POST", owner, "customers", {"first_name": "Ann"}, 201)
    normal = Decimal(mango["price"])

    async def price(who: str | None) -> Decimal:
        body = {"lines": [{"variant_id": mango["id"], "quantity": "1"}], "customer_id": who}
        quote = await _call(client, "POST", owner, "register/quote", body, device=paired["device_token"])
        return Decimal(quote["lines"][0]["unit_price"]) / normal

    async def member(*of: int, own: str | None = None) -> None:
        body = {"first_name": "Ann", "group_ids": [groups[i]["id"] for i in of], "price_list_id": own}
        await _call(client, "PUT", owner, f"customers/{ann['id']}", body)

    async def switch(name: str, on: bool) -> None:
        await _call(client, "PATCH", owner, f"price-lists/{lists[name]}", {"name": name, "is_active": on})

    assert await price(ann["id"]) == 1
    await _call(client, "PATCH", owner, f"branches/{main['id']}", {"price_list_id": lists["Store"]})
    assert await price(ann["id"]) == Decimal("1.5")
    await member(0)
    assert await price(ann["id"]) == Decimal("0.8")
    assert await price(None) == Decimal("1.5")
    await member(0, 1)  # two groups: the lower price
    assert await price(ann["id"]) == Decimal("0.7")
    await member(0, 1, own=lists["Own"])  # their own list comes first
    assert await price(ann["id"]) == Decimal("0.9")
    await switch("Own", False)  # a list that is off isn't used
    assert await price(ann["id"]) == Decimal("0.7")
    # Renaming a group keeps its list; deleting the list leaves the group without one.
    renamed = await _call(client, "PATCH", owner, f"customer-groups/{groups[1]['id']}", {"name": "Team"})
    assert renamed["price_list_id"] == lists["Staff"]
    await _call(client, "DELETE", owner, f"price-lists/{lists['Staff']}", code=200)
    rows = await _call(client, "GET", owner, "customer-groups")
    assert {r["name"]: r["price_list"] for r in rows} == {"Team": None, "VIP": "VIP"}
    assert await price(ann["id"]) == Decimal("0.8")
    await _call(client, "POST", owner, "customer-groups", {"name": "X", "price_list_id": ann["id"]}, 404)
