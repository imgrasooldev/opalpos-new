"""Stock that goes back to a supplier, and the credit they owe for it."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_auth import register
from tests.test_business import add_user
from tests.test_registers import _call
from tests.test_stock_ops import _at, _shop


async def _supplier(client: AsyncClient, s: dict[str, Any], name: str = "Vapor Supply") -> dict[str, Any]:
    made: dict[str, Any] = await _call(client, "POST", s["owner"], "suppliers", {"name": name}, 201)
    assert made["credit"] == "0.00" and made["waiting_credit"] == "0.00"
    return made


async def _credit(client: AsyncClient, s: dict[str, Any]) -> tuple[Decimal, Decimal]:
    """What the (only) supplier owes, and what is sent back without credit yet."""
    row = (await _call(client, "GET", s["owner"], "suppliers"))[0]
    return Decimal(row["credit"]), Decimal(row["waiting_credit"])


async def _stock(client: AsyncClient, s: dict[str, Any], variant: str = "mango") -> Decimal:
    return _at(await _call(client, "GET", s["owner"], "inventory"), s[variant], s["main"])


async def test_send_back_and_get_credit(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango, mint = s["owner"], s["main"], s["mango"], s["mint"]
    supplier = await _supplier(client, s)
    body = {
        "supplier_id": supplier["id"],
        "branch_id": main["id"],
        "reference": "RMA-7",
        "lines": [
            {"variant_id": mango["id"], "quantity": "3", "reason": "damaged"},
            {"variant_id": mint["id"], "quantity": "1", "unit_cost": "8.50"},
        ],
    }
    draft = await _call(client, "POST", owner, "supplier-returns", body, 201)
    assert draft["number"] == "SR-1001" and draft["status"] == "draft" and draft["credit"] is None
    assert draft["total"] == "38.50" and draft["units"] == "4.000"  # mango at its own cost, 10
    assert [(x["variant_name"], x["reason"]) for x in draft["lines"]] == [
        ("Mango", "damaged"),
        ("Mint", "other"),
    ]
    url = f"supplier-returns/{draft['id']}"
    # Only written down so far.
    assert await _stock(client, s) == 10 and await _credit(client, s) == (0, 0)
    await _call(client, "POST", owner, f"{url}/credit", {}, 409)

    lines = [{"variant_id": mango["id"], "quantity": "4", "reason": "defective"}]
    assert (await _call(client, "PATCH", owner, url, {"lines": lines}))["total"] == "40.00"
    sent = await _call(client, "POST", owner, f"{url}/send")
    assert sent["status"] == "sent" and sent["sent_by"] == "Owner One" and sent["reference"] == "RMA-7"
    assert await _stock(client, s) == 6 and await _stock(client, s, "mint") == 4
    assert await _credit(client, s) == (0, 40)
    history = await _call(client, "GET", owner, "inventory/history?reason=supplier_return")
    assert [(Decimal(h["change"]), h["note"]) for h in history["items"]] == [(-4, "SR-1001 to Vapor Supply")]
    await _call(client, "POST", owner, f"{url}/send", None, 409)
    await _call(client, "PATCH", owner, url, {"lines": lines}, 409)
    assert (await _call(client, "PATCH", owner, url, {"note": "Box 2"}))["note"] == "Box 2"

    # They give less than it cost.
    await _call(client, "POST", owner, f"{url}/credit", {"amount": "40.01"}, 422)
    done = await _call(client, "POST", owner, f"{url}/credit", {"amount": "35", "reference": "CM-1"})
    assert done["status"] == "credited" and done["credit"] == "35.00" and done["credited_at"]
    assert await _credit(client, s) == (35, 0)
    await _call(client, "POST", owner, f"{url}/credit", {}, 409)
    await _call(client, "POST", owner, f"{url}/cancel", None, 409)
    page = await _call(client, "GET", owner, f"suppliers/{supplier['id']}/credits")
    assert page["balance"] == "35.00" and page["total"] == 1
    entry = page["items"][0]
    assert (entry["kind"], entry["return_number"], entry["reference"]) == ("return", "SR-1001", "CM-1")

    # Typed wrong: delete it, and give it again in full.
    await _call(client, "DELETE", owner, f"supplier-credits/{entry['id']}")
    assert (await _call(client, "GET", owner, url))["status"] == "sent" and await _credit(client, s) == (
        0,
        40,
    )
    assert (await _call(client, "POST", owner, f"{url}/credit", {}))["credit"] == "40.00"

    for query, count in (("status=credited", 1), ("status=sent", 0), (f"branch_id={main['id']}", 1)):
        assert (await _call(client, "GET", owner, f"supplier-returns?{query}"))["total"] == count


async def test_stock_and_batches_come_back(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango = s["owner"], s["main"], s["mango"]
    supplier = await _supplier(client, s)
    soon, later = (str(date.today() + timedelta(days=d)) for d in (20, 200))
    for day, n in ((later, "5"), (soon, "2")):
        line = {"variant_id": mango["id"], "quantity": n, "expires_on": day}
        await _call(
            client,
            "POST",
            owner,
            "inventory/adjust",
            {"branch_id": main["id"], "reason": "received", "lines": [line]},
        )

    async def batches() -> dict[str, Decimal]:
        rows = (await _call(client, "GET", owner, "inventory/expiry?status=all"))["items"]
        return {r["expires_on"]: Decimal(r["quantity"]) for r in rows}

    body = {"supplier_id": supplier["id"], "branch_id": main["id"], "send": True}
    too_many = [{"variant_id": mango["id"], "quantity": "18"}]
    await _call(client, "POST", owner, "supplier-returns", body | {"lines": too_many}, 409)
    assert (await _call(client, "GET", owner, "supplier-returns"))["total"] == 0  # nothing half done
    lines = [{"variant_id": mango["id"], "quantity": "3", "reason": "expired"}]
    sent = await _call(client, "POST", owner, "supplier-returns", body | {"lines": lines}, 201)
    assert sent["status"] == "sent" and await _stock(client, s) == 14
    assert await batches() == {later: 4}  # what expires first went first

    # The supplier didn't take it.
    back = await _call(client, "POST", owner, f"supplier-returns/{sent['id']}/cancel")
    assert back["status"] == "cancelled" and await _stock(client, s) == 17
    assert await batches() == {soon: 2, later: 5} and await _credit(client, s) == (0, 0)
    await _call(client, "POST", owner, f"supplier-returns/{sent['id']}/cancel", None, 409)
    await _call(client, "PATCH", owner, f"supplier-returns/{sent['id']}", {"note": "x"}, 409)


async def test_from_a_purchase_order_and_using_the_credit(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango, mint = s["owner"], s["main"], s["mango"], s["mint"]
    supplier = await _supplier(client, s)
    other = await _supplier(client, s, "Zzz Glass")

    async def order(quantity: str) -> dict[str, Any]:
        carton = {"name": "Carton", "units": 5, "cost": "60"}
        body = {
            "supplier_id": supplier["id"],
            "branch_id": main["id"],
            "shipping": "5",
            "lines": [{"variant_id": mango["id"], "quantity": quantity, "pack": carton}],
        }
        made: dict[str, Any] = await _call(client, "POST", owner, "purchase-orders", body, 201)
        return made

    first = await order("10")
    one = {"order_id": first["id"], "lines": [{"variant_id": mango["id"], "quantity": "4"}]}
    await _call(client, "POST", owner, "supplier-returns", one, 422)  # nothing came yet
    await _call(client, "POST", owner, f"purchase-orders/{first['id']}/receive", {})
    await _call(client, "POST", owner, "supplier-returns", one | {"supplier_id": other["id"]}, 422)
    not_on_it = [{"variant_id": mint["id"], "quantity": "1"}]
    await _call(client, "POST", owner, "supplier-returns", one | {"lines": not_on_it}, 422)
    await _call(client, "POST", owner, "supplier-returns", {"lines": not_on_it}, 422)

    # Two drafts of 6 out of 10: only one can go.
    six = one | {"lines": [{"variant_id": mango["id"], "quantity": "6"}]}
    a = await _call(client, "POST", owner, "supplier-returns", six, 201)
    b = await _call(client, "POST", owner, "supplier-returns", six, 201)
    assert a["total"] == "72.00"  # 60 a carton of 5, not the average cost
    assert (a["supplier_id"], a["branch_id"], a["order_number"]) == (supplier["id"], main["id"], "PO-1001")
    await _call(client, "POST", owner, f"supplier-returns/{a['id']}/send")
    await _call(client, "POST", owner, f"supplier-returns/{b['id']}/send", None, 422)
    await _call(client, "POST", owner, f"supplier-returns/{a['id']}/credit", {})

    url = f"suppliers/{supplier['id']}/credits"
    second = await order("5")  # 60 + 5 shipping
    use = {"kind": "used", "order_id": second["id"], "amount": "50"}
    await _call(client, "POST", owner, url, use, 409)  # a draft
    await _call(client, "POST", owner, f"purchase-orders/{second['id']}/order")
    await _call(client, "POST", owner, url, use | {"amount": "72.01"}, 409)
    await _call(client, "POST", owner, url, use | {"amount": "66"}, 422)
    await _call(client, "POST", owner, f"suppliers/{other['id']}/credits", use, 409)
    used = await _call(client, "POST", owner, url, use, 201)
    assert used["amount"] == "-50.00" and used["order_number"] == "PO-1002"
    await _call(client, "POST", owner, url, use | {"amount": "16"}, 422)
    placed = await _call(client, "GET", owner, f"purchase-orders/{second['id']}")
    assert placed["total"] == "65.00" and placed["credit_used"] == "50.00"
    await _call(client, "POST", owner, f"purchase-orders/{second['id']}/cancel", None, 409)

    # The rest is paid out; then nothing is left.
    await _call(client, "POST", owner, url, {"kind": "refunded", "amount": "22", "reference": "Check 9"}, 201)
    await _call(client, "POST", owner, url, {"kind": "refunded", "amount": "0.01"}, 409)
    await _call(client, "POST", owner, url, {"kind": "added", "amount": "5", "order_id": second["id"]}, 422)
    added = await _call(client, "POST", owner, url, {"kind": "added", "amount": "5", "note": "Promo"}, 201)
    page = await _call(client, "GET", owner, f"{url}?page_size=2")
    assert page["balance"] == "5.00" and page["total"] == 4 and len(page["items"]) == 2

    # Credit that was used can't be deleted from under it.
    of_return = next(r for r in (await _call(client, "GET", owner, url))["items"] if r["kind"] == "return")
    await _call(client, "DELETE", owner, f"supplier-credits/{of_return['id']}", None, 409)
    await _call(client, "DELETE", owner, f"supplier-credits/{used['id']}")
    await _call(client, "DELETE", owner, f"supplier-credits/{added['id']}")
    assert (await _call(client, "GET", owner, url))["balance"] == "50.00"
    await _call(client, "POST", owner, f"purchase-orders/{second['id']}/cancel")


async def test_who_may_and_other_shops(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango = s["owner"], s["main"], s["mango"]
    supplier = await _supplier(client, s)
    body = {
        "supplier_id": supplier["id"],
        "branch_id": main["id"],
        "lines": [{"variant_id": mango["id"], "quantity": "1"}],
    }
    cashier = await add_user(client, owner, Role.Cashier)
    await _call(client, "GET", cashier, "supplier-returns", None, 403)
    role = next(r for r in await _call(client, "GET", owner, "team/roles") if r["name"] == "Cashier")
    more = [*role["permissions"], "purchases.view", "purchases.order"]
    await _call(client, "PATCH", owner, f"team/roles/{role['id']}", {"permissions": more})
    # May write it, not take the stock off.
    await _call(client, "POST", cashier, "supplier-returns", body | {"send": True}, 403)
    draft = await _call(client, "POST", cashier, "supplier-returns", body, 201)
    await _call(client, "POST", cashier, f"supplier-returns/{draft['id']}/send", None, 403)
    manager = await add_user(client, owner, Role.Manager)
    await _call(client, "POST", manager, f"supplier-returns/{draft['id']}/send")
    await _call(client, "POST", manager, f"supplier-returns/{draft['id']}/credit", {})
    url = f"suppliers/{supplier['id']}/credits"
    entry = (await _call(client, "GET", manager, url))["items"][0]

    other = await register(
        client,
        business_name="Other Shop",
        username="other.owner",
        email="other@example.com",
        phone="+12125550177",
    )
    assert (await _call(client, "GET", other, "supplier-returns"))["total"] == 0
    await _call(client, "POST", other, "supplier-returns", body, 404)
    await _call(client, "GET", other, f"supplier-returns/{draft['id']}", None, 404)
    await _call(client, "GET", other, url, None, 404)
    await _call(client, "POST", other, url, {"kind": "added", "amount": "1"}, 404)
    await _call(client, "DELETE", other, f"supplier-credits/{entry['id']}", None, 404)
