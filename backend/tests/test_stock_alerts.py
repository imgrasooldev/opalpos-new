"""Expiry batches (FEFO through transfers, write-off), suppliers on items, reorder by supplier, incoming, alerts."""

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from httpx import AsyncClient

from app.core.database import SessionLocal
from app.modules.inventory import alerts
from tests.test_registers import _call
from tests.test_stock_ops import _at, _shop


def _today() -> date:
    return datetime.now(ZoneInfo("America/New_York")).date()


async def _receive(
    client: AsyncClient, s: dict[str, Any], variant: dict[str, Any], qty: str, days: int, code: str | None
) -> None:
    line = {
        "variant_id": variant["id"],
        "quantity": qty,
        "expires_on": (_today() + timedelta(days=days)).isoformat(),
    }
    if code:
        line["lot_code"] = code
    body = {"branch_id": s["main"]["id"], "reason": "received", "lines": [line]}
    await _call(client, "POST", s["owner"], "inventory/adjust", body)


async def test_expiry_batches(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, uptown, mango = s["owner"], s["main"], s["uptown"], s["mango"]
    await _receive(client, s, mango, "5", -10, "A1")  # already expired
    await _receive(client, s, mango, "5", 10, "B2")  # expires soon
    await _receive(client, s, mango, "3", 200, None)  # later
    page = await _call(client, "GET", owner, f"inventory/expiry?branch_id={main['id']}")
    assert page["expired"] == 1 and page["expiring_soon"] == 1 and page["warn_days"] == 30
    assert [(r["lot_code"], r["quantity"]) for r in page["items"]] == [("B2", "5.000")]
    assert page["items"][0]["days_left"] == 10 and page["items"][0]["value"] == "50.00"
    everything = await _call(client, "GET", owner, "inventory/expiry?status=all")
    assert [r["lot_code"] for r in everything["items"]] == ["A1", "B2", None]

    # Sending takes the batch that expires first; the receiver gets those batches (as far as they arrived).
    body = {
        "from_branch_id": main["id"],
        "to_branch_id": uptown["id"],
        "send": True,
        "lines": [{"variant_id": mango["id"], "quantity": "6"}],
    }
    sent = await _call(client, "POST", owner, "inventory/transfers", body, 201)
    await _call(
        client,
        "POST",
        owner,
        f"inventory/transfers/{sent['id']}/receive",
        {"lines": [{"variant_id": mango["id"], "received": "4"}]},
    )
    there = await _call(client, "GET", owner, f"inventory/expiry?branch_id={uptown['id']}&status=all")
    assert [(r["lot_code"], r["quantity"], r["days_left"]) for r in there["items"]] == [("A1", "4.000", -10)]
    here = await _call(client, "GET", owner, f"inventory/expiry?branch_id={main['id']}&status=all")
    assert [(r["lot_code"], r["quantity"]) for r in here["items"]] == [("B2", "4.000"), (None, "3.000")]

    # Fix a batch's date, then write the expired one off.
    lot = there["items"][0]
    await _call(
        client,
        "PATCH",
        owner,
        f"inventory/lots/{lot['id']}",
        {"expires_on": lot["expires_on"], "lot_code": "A1-x"},
        204,
    )
    await _call(client, "POST", owner, f"inventory/lots/{lot['id']}/write-off", {"note": "Binned"}, 204)
    await _call(client, "POST", owner, f"inventory/lots/{lot['id']}/write-off", {}, 409)
    stock = await _call(client, "GET", owner, "inventory")
    assert _at(stock, mango, uptown) == 0
    history = await _call(client, "GET", owner, "inventory/history?reason=expired")
    assert history["items"][0]["note"].endswith("batch A1-x. Binned")
    assert (await _call(client, "GET", owner, f"inventory/expiry?branch_id={uptown['id']}&status=all"))[
        "items"
    ] == []

    # Selling or counting down takes the soonest batch first too.
    await _call(
        client,
        "POST",
        owner,
        "inventory/adjust",
        {
            "branch_id": main["id"],
            "reason": "recount",
            "lines": [{"variant_id": mango["id"], "quantity": "15"}],
        },
    )
    here = await _call(client, "GET", owner, f"inventory/expiry?branch_id={main['id']}&status=all")
    assert [(r["lot_code"], r["quantity"]) for r in here["items"]] == [("B2", "2.000"), (None, "3.000")]

    settings = await _call(client, "GET", owner, "inventory/alert-settings")
    assert settings == {"expiry_warn_days": 30, "stock_alert_email": True}
    await _call(
        client, "PUT", owner, "inventory/alert-settings", {"expiry_warn_days": 5, "stock_alert_email": False}
    )
    assert (await _call(client, "GET", owner, "inventory/expiry"))["expiring_soon"] == 0


async def test_suppliers_reorder_incoming_and_alerts(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango, mint = s["owner"], s["main"], s["mango"], s["mint"]
    vapor = await _call(client, "POST", owner, "suppliers", {"name": "Vapor Supply"}, 201)
    other = await _call(client, "POST", owner, "suppliers", {"name": "Other Co"}, 201)
    juice = await _call(
        client,
        "POST",
        owner,
        "products",
        {
            "name": "Juice",
            "variants": [{"price": "15", "cost": "6", "reorder_point": "5", "stock": {main["id"]: "1"}}],
        },
        201,
    )

    # A placed order shows as incoming; receiving it teaches the item its supplier and keeps the batch.
    order = await _call(
        client,
        "POST",
        owner,
        "purchase-orders",
        {
            "supplier_id": vapor["id"],
            "branch_id": main["id"],
            "lines": [{"variant_id": mint["id"], "quantity": "6", "unit_cost": "9"}],
        },
        201,
    )
    stock = await _call(client, "GET", owner, f"inventory?branch_id={main['id']}")
    assert (
        next(r for r in stock["items"] if r["variant_id"] == mint["id"])["incoming"] == "0"
    )  # drafts don't count
    await _call(client, "POST", owner, f"purchase-orders/{order['id']}/order")
    stock = await _call(client, "GET", owner, f"inventory?branch_id={main['id']}")
    assert next(r for r in stock["items"] if r["variant_id"] == mint["id"])["incoming"] == "6.000"
    expires = (_today() + timedelta(days=90)).isoformat()
    await _call(
        client,
        "POST",
        owner,
        f"purchase-orders/{order['id']}/receive",
        {"lines": [{"variant_id": mint["id"], "received": "6", "expires_on": expires, "lot_code": "L9"}]},
    )
    product = await _call(client, "GET", owner, f"products/{s['product']['id']}")
    assert product["supplier_id"] == vapor["id"]
    lots = await _call(client, "GET", owner, "inventory/expiry?status=all")
    assert [(r["lot_code"], r["quantity"]) for r in lots["items"]] == [("L9", "6.000")]

    # Supplier code on the item shows on orders.
    edit = {k: product[k] for k in ("name", "category_id", "option_names", "track_stock")}
    edit["variants"] = [
        {k: v[k] for k in ("id", "option_values", "sku", "price", "cost")}
        | {"supplier_code": f"VS-{v['sku']}"}
        for v in product["variants"]
    ]
    saved = await _call(client, "PUT", owner, f"products/{product['id']}", edit)
    assert saved["supplier_id"] == vapor["id"]  # left out = kept
    assert {v["supplier_code"] for v in saved["variants"]} == {"VS-GB-M", "VS-GB-T"}

    # Everything low becomes one draft per supplier; items with no supplier are counted, not ordered.
    await _call(
        client,
        "PUT",
        owner,
        "inventory/reorder",
        {
            "branch_id": main["id"],
            "lines": [
                {"variant_id": mango["id"], "reorder_point": "20"},
                {"variant_id": mint["id"], "reorder_point": "20"},
            ],
        },
    )
    # All locations: an item low at any one location counts as low.
    low = await _call(client, "GET", owner, "inventory?status=low")
    assert {r["sku"] for r in low["items"]} >= {"GB-M", "GB-T"}
    assert (await _call(client, "GET", owner, "inventory/summary"))["low_stock"] == 3
    made = await _call(client, "POST", owner, "purchase-orders/reorder", {"branch_id": main["id"]}, 201)
    assert made["without_supplier"] == 1 and len(made["orders"]) == 1
    draft = await _call(client, "GET", owner, f"purchase-orders/{made['orders'][0]['id']}")
    assert draft["supplier_name"] == "Vapor Supply" and draft["status"] == "draft"
    assert {(line["sku"], line["supplier_code"]) for line in draft["lines"]} == {
        ("GB-M", "VS-GB-M"),
        ("GB-T", "VS-GB-T"),
    }
    # Already on a draft: not suggested again. Another supplier sees only items with no supplier.
    assert await _call(
        client, "GET", owner, f"purchase-orders/suggest?branch_id={main['id']}&supplier_id={vapor['id']}"
    ) == [
        r
        for r in await _call(client, "GET", owner, f"purchase-orders/suggest?branch_id={main['id']}")
        if r["supplier_id"] is None
    ]
    only = await _call(
        client, "GET", owner, f"purchase-orders/suggest?branch_id={main['id']}&supplier_id={other['id']}"
    )
    assert [r["variant_id"] for r in only] == [juice["variants"][0]["id"]]

    # Alerts: mint runs out now; then the hourly job rings the bell and the morning summary goes out.
    await _call(
        client,
        "POST",
        owner,
        "inventory/adjust",
        {
            "branch_id": main["id"],
            "reason": "damaged",
            "lines": [{"variant_id": mint["id"], "quantity": "10"}],
        },
    )
    counts = await _call(client, "GET", owner, "inventory/alerts")
    assert counts == {"out_of_stock": 1, "low_stock": 2, "expiring_soon": 0, "expired": 0, "warn_days": 30}
    async with SessionLocal() as session:
        report = await alerts.run(session, now=datetime.now(UTC) + timedelta(hours=1))
    assert report.startswith("1 ran-out")
    local_noon = datetime.combine(
        _today() + timedelta(days=1), datetime.min.time(), ZoneInfo("America/New_York")
    ).replace(hour=12)
    async with SessionLocal() as session:
        await alerts.run(session, now=local_noon.astimezone(UTC))
    async with SessionLocal() as session:
        again = await alerts.run(session, now=local_noon.astimezone(UTC))
    assert again == "0 ran-out alert(s), 0 morning summary alert(s)"
    inbox = await _call(client, "GET", owner, "notifications")
    titles = [n["title"] for n in inbox["items"]]
    assert "Main branch: 1 item just ran out" in titles
    assert any(t.startswith("Main branch: 1 out of stock, 2 low") for t in titles)
    assert next(n for n in inbox["items"] if "ran out" in n["title"])["body"] == "Geek Bar (Mint)"
