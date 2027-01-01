"""Inventory between and within locations: transfers, stock counts, per-location reorder, purchasing."""

from decimal import Decimal
from typing import Any

from httpx import AsyncClient

from app.modules.auth.models import Role
from app.modules.catalog.barcodes import same
from tests.test_auth import register
from tests.test_business import add_user
from tests.test_registers import _call


async def _shop(client: AsyncClient) -> dict[str, Any]:
    owner = await register(client)
    main = (await _call(client, "GET", owner, "branches"))[0]
    uptown = await _call(client, "POST", owner, "branches", {"name": "Uptown"}, 201)
    category = await _call(client, "POST", owner, "categories", {"name": "Disposables"}, 201)
    product = await _call(
        client,
        "POST",
        owner,
        "products",
        {
            "name": "Geek Bar",
            "category_id": category["id"],
            "option_names": ["Flavor"],
            "variants": [
                {
                    "option_values": ["Mango"],
                    "sku": "GB-M",
                    "price": "20",
                    "cost": "10",
                    "stock": {main["id"]: "10"},
                },
                {
                    "option_values": ["Mint"],
                    "sku": "GB-T",
                    "price": "20",
                    "cost": "10",
                    "stock": {main["id"]: "4"},
                },
            ],
        },
        201,
    )
    mango, mint = product["variants"]
    return {
        "owner": owner,
        "main": main,
        "uptown": uptown,
        "mango": mango,
        "mint": mint,
        "category": category,
        "product": product,
    }


def _at(stock: dict[str, Any], variant: dict[str, Any], branch: dict[str, Any]) -> Decimal:
    row = next(r for r in stock["items"] if r["variant_id"] == variant["id"])
    return Decimal(row["by_location"].get(branch["id"], "0"))


async def test_transfer_between_locations(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, uptown, mango, mint = s["owner"], s["main"], s["uptown"], s["mango"], s["mint"]
    body = {
        "from_branch_id": main["id"],
        "to_branch_id": uptown["id"],
        "lines": [{"variant_id": mango["id"], "quantity": "6"}, {"variant_id": mint["id"], "quantity": "2"}],
    }
    await _call(client, "POST", owner, "inventory/transfers", body | {"to_branch_id": main["id"]}, 422)
    draft = await _call(client, "POST", owner, "inventory/transfers", body, 201)
    assert draft["number"] == "T-1001" and draft["status"] == "draft" and draft["units"] == "8.000"

    # A draft moves nothing; more than the sender has can't be sent.
    stock = await _call(client, "GET", owner, "inventory")
    assert _at(stock, mango, main) == 10
    big = [{"variant_id": mango["id"], "quantity": "60"}]
    await _call(client, "PATCH", owner, f"inventory/transfers/{draft['id']}", {"lines": big})
    await _call(client, "POST", owner, f"inventory/transfers/{draft['id']}/send", None, 409)
    await _call(client, "PATCH", owner, f"inventory/transfers/{draft['id']}", {"lines": body["lines"]})

    # Sent: off the sender's shelf at once, on its way.
    sent = await _call(client, "POST", owner, f"inventory/transfers/{draft['id']}/send")
    assert sent["status"] == "in_transit" and sent["sent_by"]
    stock = await _call(client, "GET", owner, "inventory")
    assert _at(stock, mango, main) == 4 and _at(stock, mango, uptown) == 0
    await _call(client, "PATCH", owner, f"inventory/transfers/{draft['id']}", {"note": "x"}, 409)

    # Received short: 5 of 6 mango arrived; the gap stays on the transfer.
    receive = {"lines": [{"variant_id": mango["id"], "received": "5"}]}
    await _call(
        client,
        "POST",
        owner,
        f"inventory/transfers/{draft['id']}/receive",
        {"lines": [{"variant_id": mango["id"], "received": "7"}]},
        422,
    )
    done = await _call(client, "POST", owner, f"inventory/transfers/{draft['id']}/receive", receive)
    assert done["status"] == "received" and done["received_units"] == "7.000"
    line = next(x for x in done["lines"] if x["variant_id"] == mango["id"])
    assert line["quantity"] == "6.000" and line["received_quantity"] == "5.000"
    stock = await _call(client, "GET", owner, "inventory")
    assert _at(stock, mango, uptown) == 5 and _at(stock, mint, uptown) == 2
    await _call(client, "POST", owner, f"inventory/transfers/{draft['id']}/cancel", None, 409)

    history = await _call(client, "GET", owner, "inventory/history?reason=transfer_out")
    assert history["total"] == 2 and "to Uptown" in history["items"][0]["note"]

    # Cancelled on the way: stock goes back to the sender.
    two = [{"variant_id": mango["id"], "quantity": "2"}, {"variant_id": mint["id"], "quantity": "2"}]
    again = await _call(
        client, "POST", owner, "inventory/transfers", body | {"lines": two, "send": True}, 201
    )
    assert again["status"] == "in_transit" and again["number"] == "T-1002"
    stock = await _call(client, "GET", owner, "inventory")
    assert _at(stock, mint, main) == 0
    await _call(client, "POST", owner, f"inventory/transfers/{again['id']}/cancel")
    stock = await _call(client, "GET", owner, "inventory")
    assert _at(stock, mango, main) == 4 and _at(stock, mint, main) == 2
    listed = await _call(
        client, "GET", owner, f"inventory/transfers?branch_id={uptown['id']}&status=cancelled"
    )
    assert [t["number"] for t in listed["items"]] == ["T-1002"]

    # A manager who works only at Main can send from Main but not receive at Uptown.
    manager = await add_user(client, owner, Role.Manager)
    users = await _call(client, "GET", owner, "team/users")
    row = next(u for u in users if u["username"] == "manager.one")
    await _call(client, "PATCH", owner, f"team/users/{row['id']}", {"branch_ids": [main["id"]]})
    small = body | {"lines": [{"variant_id": mango["id"], "quantity": "1"}], "send": True}
    third = await _call(client, "POST", manager, "inventory/transfers", small, 201)
    await _call(client, "POST", manager, f"inventory/transfers/{third['id']}/receive", {}, 403)
    await _call(client, "POST", owner, f"inventory/transfers/{third['id']}/receive", {})

    # A cashier can't move stock.
    cashier = await add_user(client, owner, Role.Cashier)
    await _call(client, "POST", cashier, "inventory/transfers", body, 403)


async def test_stock_count_and_location_reorder(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango, mint = s["owner"], s["main"], s["mango"], s["mint"]

    count = await _call(
        client,
        "POST",
        owner,
        "inventory/counts",
        {"branch_id": main["id"], "category_id": s["category"]["id"]},
        201,
    )
    assert count["number"] == "C-1001" and count["name"] == "Disposables" and count["items"] == 2
    await _call(client, "POST", owner, f"inventory/counts/{count['id']}/finish", {}, 422)

    saved = await _call(
        client,
        "PUT",
        owner,
        f"inventory/counts/{count['id']}/lines",
        {"lines": [{"variant_id": mango["id"], "counted": "8"}]},
    )
    assert saved["counted_items"] == 1 and saved["units_difference"] == "-2.000"
    assert saved["value_difference"] == "-20.00"

    # Two sold while counting: the difference is worked out when applied, so it's still -2... from 8.
    await _call(
        client,
        "POST",
        owner,
        "inventory/adjust",
        {
            "branch_id": main["id"],
            "reason": "damaged",
            "lines": [{"variant_id": mango["id"], "quantity": "1"}],
        },
    )
    done = await _call(
        client, "POST", owner, f"inventory/counts/{count['id']}/finish", {"zero_uncounted": True}
    )
    assert done["status"] == "done"
    lines = {x["variant_id"]: x for x in done["lines"]}
    assert lines[mango["id"]]["on_hand"] == "9.000" and lines[mango["id"]]["difference"] == "-1.000"
    assert lines[mint["id"]]["counted"] == "0.000"
    stock = await _call(client, "GET", owner, "inventory")
    assert _at(stock, mango, main) == 8 and _at(stock, mint, main) == 0
    history = await _call(client, "GET", owner, "inventory/history?reason=count")
    assert history["total"] == 2 and history["items"][0]["note"] == "Stock count C-1001"
    await _call(
        client, "PUT", owner, f"inventory/counts/{count['id']}/lines", {"lines": saved["lines"][:1]}, 409
    )

    # Start empty and scan: a scanned item joins the count.
    scan = await _call(client, "POST", owner, "inventory/counts", {"branch_id": main["id"]}, 201)
    assert scan["items"] == 0
    scan = await _call(
        client,
        "PUT",
        owner,
        f"inventory/counts/{scan['id']}/lines",
        {"lines": [{"variant_id": mint["id"], "counted": "3"}]},
    )
    assert scan["items"] == 1
    cancelled = await _call(client, "POST", owner, f"inventory/counts/{scan['id']}/cancel")
    assert cancelled["status"] == "cancelled"
    assert (await _call(client, "GET", owner, "inventory/counts?status=done"))["total"] == 1

    # Main's own reorder point and shelf spot; low stock goes by it.
    await _call(
        client,
        "PUT",
        owner,
        "inventory/reorder",
        {
            "branch_id": main["id"],
            "lines": [{"variant_id": mango["id"], "reorder_point": "10", "restock_to": "5"}],
        },
        422,
    )
    await _call(
        client,
        "PUT",
        owner,
        "inventory/reorder",
        {
            "branch_id": main["id"],
            "lines": [
                {
                    "variant_id": mango["id"],
                    "reorder_point": "10",
                    "restock_to": "24",
                    "bin_location": "Rack 2 / Row 1",
                }
            ],
        },
    )
    low = await _call(client, "GET", owner, f"inventory?branch_id={main['id']}&status=low")
    row = next(r for r in low["items"] if r["variant_id"] == mango["id"])
    assert row["low"] and row["restock_to"] == "24.000" and row["bin_location"] == "Rack 2 / Row 1"
    summary = await _call(client, "GET", owner, f"inventory/summary?branch_id={main['id']}")
    assert summary["low_stock"] == 1


async def test_suppliers_and_purchase_orders(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, uptown, mango, mint = s["owner"], s["main"], s["uptown"], s["mango"], s["mint"]

    supplier = await _call(
        client,
        "POST",
        owner,
        "suppliers",
        {"name": "Vape Wholesale NY", "phone": "212 555 0100", "email": "", "account_number": "A-77"},
        201,
    )
    assert supplier["phone"] == "(212) 555-0100" and supplier["email"] is None
    await _call(client, "POST", owner, "suppliers", {"name": "vape wholesale ny"}, 409)

    # Suggested order: Main's mango is at its reorder point.
    await _call(
        client,
        "PUT",
        owner,
        "inventory/reorder",
        {
            "branch_id": main["id"],
            "lines": [{"variant_id": mango["id"], "reorder_point": "10", "restock_to": "30"}],
        },
    )
    suggest = await _call(client, "GET", owner, f"purchase-orders/suggest?branch_id={main['id']}")
    assert [(x["sku"], x["suggested"]) for x in suggest] == [("GB-M", "20.000")]

    order = await _call(
        client,
        "POST",
        owner,
        "purchase-orders",
        {
            "supplier_id": supplier["id"],
            "branch_id": main["id"],
            "shipping": "5",
            "lines": [
                {"variant_id": mango["id"], "quantity": "20", "unit_cost": "13"},
                {"variant_id": mint["id"], "quantity": "6", "unit_cost": "10"},
            ],
        },
        201,
    )
    assert order["number"] == "PO-1001" and order["subtotal"] == "320.00" and order["total"] == "325.00"
    # Already on order: nothing more to suggest.
    assert await _call(client, "GET", owner, f"purchase-orders/suggest?branch_id={main['id']}") == []

    placed = await _call(client, "POST", owner, f"purchase-orders/{order['id']}/order")
    assert placed["status"] == "ordered"
    await _call(client, "PATCH", owner, f"purchase-orders/{order['id']}", {"branch_id": uptown["id"]}, 409)
    await _call(client, "PATCH", owner, f"purchase-orders/{order['id']}", {"reference": "INV-9"})

    # Part arrives: 10 mango at $13 on top of 10 at $10 -> average cost $11.50.
    part = await _call(
        client,
        "POST",
        owner,
        f"purchase-orders/{order['id']}/receive",
        {"lines": [{"variant_id": mango["id"], "received": "10"}]},
    )
    assert part["status"] == "partial" and part["received_units"] == "10.000"
    product = await _call(client, "GET", owner, f"products/{s['product']['id']}")
    assert next(v for v in product["variants"] if v["id"] == mango["id"])["cost"] == "11.50"
    await _call(client, "POST", owner, f"purchase-orders/{order['id']}/cancel", None, 409)

    # The rest, at a different invoice price for mint, without changing costs.
    rest = await _call(
        client,
        "POST",
        owner,
        f"purchase-orders/{order['id']}/receive",
        {"lines": [{"variant_id": mint["id"], "received": "6", "unit_cost": "9"}], "update_cost": False},
    )
    assert rest["status"] == "partial"
    closed = await _call(client, "POST", owner, f"purchase-orders/{order['id']}/close")
    assert closed["status"] == "closed"
    stock = await _call(client, "GET", owner, "inventory")
    assert _at(stock, mango, main) == 20 and _at(stock, mint, main) == 10
    history = await _call(client, "GET", owner, "inventory/history?reason=purchase")
    assert history["total"] == 2 and history["items"][0]["note"] == "PO-1001"

    listed = await _call(client, "GET", owner, f"purchase-orders?supplier_id={supplier['id']}&status=closed")
    assert listed["total"] == 1
    suppliers = await _call(client, "GET", owner, "suppliers")
    assert suppliers[0]["open_orders"] == 0
    off = await _call(client, "PATCH", owner, f"suppliers/{supplier['id']}", {"is_active": False})
    assert not off["is_active"] and await _call(client, "GET", owner, "suppliers") == []

    # Cashiers don't see purchasing; the default manager role does.
    cashier = await add_user(client, owner, Role.Cashier)
    await _call(client, "GET", cashier, "purchase-orders", None, 403)
    manager = await add_user(client, owner, Role.Manager)
    assert (await _call(client, "GET", manager, "purchase-orders"))["total"] == 1


def test_one_barcode_written_in_several_ways() -> None:
    assert set(same("012345678905")) == {"012345678905", "0012345678905"}
    # A small barcode and the long one it stands for.
    small = {"04252614", "042100005264", "0042100005264"}
    assert set(same("04252614")) == set(same("042100005264")) == set(same("0042100005264")) == small
    for short in ("01234531", "01234543", "01234558"):
        long = next(c for c in same(short) if len(c) == 12)
        assert short in same(long)
    assert same("96385074") == ["96385074"]  # an EAN-8 is something else
    assert same("Sku-12") == ["sku-12"]


async def test_count_by_scanning(client: AsyncClient) -> None:
    owner = await register(client)
    made = await _call(
        client,
        "POST",
        owner,
        "products",
        {
            "name": "Geek Bar",
            "option_names": ["Flavor"],
            "variants": [
                {
                    "option_values": ["Mint"],
                    "price": "20",
                    "barcode": "012345678905",
                    "packs": [{"name": "Carton", "units": 10, "barcode": "CTN-1"}],
                },
                {"option_values": ["Mango"], "price": "20"},
            ],
        },
        201,
    )
    mint, mango = (v["id"] for v in made["variants"])
    main = (await _call(client, "GET", owner, "branches"))[0]
    count = await _call(client, "POST", owner, "inventory/counts", {"branch_id": main["id"]}, 201)
    url = f"inventory/counts/{count['id']}/scan"

    async def scan(body: dict[str, Any], code: int = 200, who: Any = owner) -> Any:
        return await _call(client, "POST", who, url, body, code)

    one = await scan({"code": "012345678905"})
    assert (one["variant_id"], Decimal(one["counted"]), one["pack_name"]) == (mint, 1, None)
    # A phone may read the same barcode with a 0 in front.
    assert Decimal((await scan({"code": "0012345678905"}))["counted"]) == 2
    carton = await scan({"code": "ctn-1", "quantity": "2"})
    assert (Decimal(carton["counted"]), Decimal(carton["added"]), carton["pack_units"]) == (22, 20, 10)
    fixed = await scan({"variant_id": mint, "quantity": "7", "replace": True})
    assert (Decimal(fixed["counted"]), Decimal(fixed["added"])) == (7, -15)

    # Nobody has it: 404, then it is saved on the item picked.
    assert (await scan({"code": "999"}, 404))["error"]["code"] == "unknown_barcode"
    helper = await add_user(client, owner, Role.Cashier)
    await scan({"code": "999", "variant_id": mango}, 403, helper)
    learned = await scan({"code": "999", "variant_id": mango})
    assert (learned["barcode"], learned["items"], learned["counted_items"]) == ("999", 2, 2)
    await scan({"code": "888", "variant_id": mango})
    assert Decimal((await scan({"code": "888"}))["counted"]) == 3
    product = await _call(client, "GET", owner, f"products/{made['id']}")
    saved = next(v for v in product["variants"] if v["id"] == mango)
    assert (saved["barcode"], [p["barcode"] for p in saved["packs"]]) == ("999", ["888"])
    assert (await scan({"code": "999", "variant_id": mint}, 409))["error"]["code"] == "barcode_taken"

    await scan({}, 422)
    await scan({"variant_id": mint, "quantity": "1.5"}, 422)
    done = await _call(client, "POST", owner, f"inventory/counts/{count['id']}/finish", {})
    assert {x["variant_id"]: Decimal(x["counted"]) for x in done["lines"]} == {mint: 7, mango: 3}
    await scan({"code": "999"}, 409)
