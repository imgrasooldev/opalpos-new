"""Cartons and extra barcodes of an item, and buying in cartons."""

import csv
import io
from decimal import Decimal
from typing import Any

from httpx import AsyncClient

from tests.test_auth import register
from tests.test_item_details import _put
from tests.test_offline import _device, _get, _items
from tests.test_registers import _call
from tests.test_stock_ops import _shop

CARTON = {"name": "Carton", "units": 10, "barcode": "CASE-1"}
OTHER = {"barcode": "NEW-UPC"}


async def _packed(client: AsyncClient, s: dict[str, Any], *packs: dict[str, Any]) -> dict[str, Any]:
    """Mango with these packs; Mint as it is."""
    mango, mint = (
        {k: s[v][k] for k in ("id", "option_values", "price", "sku", "cost")} for v in ("mango", "mint")
    )
    return await _put(client, s["owner"], s["product"], variants=[mango | {"packs": list(packs)}, mint])


async def test_packs_and_barcodes(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, mango = s["owner"], s["mango"]
    saved = await _packed(client, s, CARTON, OTHER, {"units": 5})
    assert saved["variants"][0]["packs"] == [
        CARTON,
        {"name": None, "units": 1, "barcode": "NEW-UPC"},
        {"name": "Pack of 5", "units": 5, "barcode": None},
    ]
    assert saved["variants"][1]["packs"] == []

    # A scan says which pack it was.
    hit = (await _call(client, "GET", owner, "variants?search=case-1"))[0]
    assert hit["variant_id"] == mango["id"] and hit["pack"] == CARTON and len(hit["packs"]) == 3
    hit = (await _call(client, "GET", owner, "variants?search=NEW-UPC"))[0]
    assert hit["variant_id"] == mango["id"] and hit["pack"]["units"] == 1
    assert (await _call(client, "GET", owner, "variants?search=GB-M"))[0]["pack"] is None
    for url in ("products?search=CASE-1", "inventory?search=CASE-1"):
        assert (await _call(client, "GET", owner, url))["total"] == 1
    assert (await _call(client, "GET", owner, "search?q=new-upc"))["hits"][0]["title"] == "Geek Bar"

    # An app that doesn't know about packs leaves them alone; an empty list takes them away.
    kept = await _put(client, owner, s["product"])
    assert len(kept["variants"][0]["packs"]) == 3
    assert (await _packed(client, s))["variants"][0]["packs"] == []


async def test_a_barcode_is_used_once(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, product = s["owner"], s["product"]
    await _packed(client, s, CARTON)
    item = {"name": "Other", "variants": [{"price": "5"}]}
    for variant in ({"barcode": "case-1"}, {"packs": [CARTON]}):
        body = item | {"variants": [{"price": "5"} | variant]}
        assert (await _call(client, "POST", owner, "products", body, 409))["error"]["code"] == "barcode_taken"
    await _call(
        client, "POST", owner, "products", item | {"variants": [{"price": "5", "barcode": "UPC-9"}]}, 201
    )

    mango, mint = ({k: v[k] for k in ("id", "option_values", "price")} for v in product["variants"])

    async def put(a: dict[str, Any], b: dict[str, Any], code: int = 200) -> Any:
        body = {"name": "Geek Bar", "option_names": ["Flavor"], "variants": [mango | a, mint | b]}
        return await _call(client, "PUT", owner, f"products/{product['id']}", body, code)

    await put({"packs": [{"units": 3, "barcode": "UPC-9"}]}, {}, 409)
    # Mango's own packs weren't sent, so they stay, and Mint can't have the code.
    await put({}, {"barcode": "CASE-1"}, 409)
    await put({"packs": [CARTON]}, {"packs": [CARTON]}, 422)
    await put({"barcode": "CASE-1", "packs": [CARTON]}, {}, 422)
    await put({"packs": [{"units": 1}]}, {}, 422)
    # Moving it from one to the other is fine.
    moved = await put({"packs": []}, {"packs": [CARTON]})
    assert [len(v["packs"]) for v in moved["variants"]] == [0, 1]
    # Another shop can have the same barcode.
    there = await register(
        client, email="b@two.com", phone="(415) 555-0188", business_name="Two", username="two.owner"
    )
    await _call(
        client, "POST", there, "products", item | {"variants": [{"price": "5", "packs": [CARTON]}]}, 201
    )


async def test_buying_in_cartons(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mint = s["owner"], s["main"], s["mint"]
    await _packed(client, s, CARTON | {"units": 12})
    supplier = await _call(client, "POST", owner, "suppliers", {"name": "Vape Wholesale"}, 201)
    line = {
        "variant_id": s["mango"]["id"],
        "quantity": "24",
        "pack": {"name": "Carton", "units": 12, "cost": "95"},
    }
    plain = {"variant_id": mint["id"], "quantity": "5", "unit_cost": "8"}
    body = {"supplier_id": supplier["id"], "branch_id": main["id"], "lines": [line, plain]}
    await _call(client, "POST", owner, "purchase-orders", body | {"lines": [line | {"quantity": "20"}]}, 422)
    await _call(
        client, "POST", owner, "purchase-orders", body | {"lines": [plain | {"unit_cost": None}]}, 422
    )
    order = await _call(client, "POST", owner, "purchase-orders", body, 201)
    mango_line, mint_line = order["lines"]
    # 95 / 12 isn't whole cents; the total still is what the invoice says.
    assert (mango_line["quantity"], mango_line["unit_cost"], mango_line["line_total"]) == (
        "24.000",
        "7.92",
        "190.00",
    )
    assert mango_line["pack"] == {"name": "Carton", "units": 12, "cost": "95.00"}
    assert [p["units"] for p in mango_line["packs"]] == [12]
    assert mint_line["pack"] is None and order["subtotal"] == "230.00"

    url = f"purchase-orders/{order['id']}"
    await _call(client, "POST", owner, f"{url}/order")
    # One carton came, dearer than ordered; loose ones are fine too.
    first = [{"variant_id": s["mango"]["id"], "received": "12", "pack_cost": "101"}]
    part = await _call(client, "POST", owner, f"{url}/receive", {"lines": first})
    assert part["status"] == "partial"
    assert (part["lines"][0]["pack"]["cost"], part["lines"][0]["unit_cost"]) == ("101.00", "8.42")
    done = await _call(client, "POST", owner, f"{url}/receive", {})
    assert done["status"] == "received" and done["lines"][0]["received_quantity"] == "24.000"
    after = (await _call(client, "GET", owner, f"products/{s['product']['id']}"))["variants"][0]
    assert after["stock"][main["id"]] == "34.000"
    cost = (Decimal(100) + Decimal(202)) / 34
    assert abs(Decimal(after["cost"]) - cost) <= Decimal("0.01")

    # Stock added by hand: the carton's price shared over what is in it, to 4 decimals.
    lines = [{"variant_id": s["mango"]["id"], "quantity": "12", "unit_cost": "7.9167"}]
    more = {"branch_id": main["id"], "reason": "received", "lines": lines}
    await _call(client, "POST", owner, "inventory/adjust", more)


async def test_registers_get_the_packs(client: AsyncClient) -> None:
    s = await _shop(client)
    device = await _device(client, s["owner"], s["main"]["id"])
    old = await _get(client, device)
    await _packed(client, s, CARTON)
    new = await _get(client, device, old["version"])
    assert new["data"]["items"][0]["version"] != old["data"]["items"][0]["version"]
    item = (await _items(client, device, [s["product"]["id"]]))["Geek Bar"]
    assert item["version"] == new["data"]["items"][0]["version"]
    assert [v["packs"] for v in item["variants"]] == [[CARTON], []]


async def test_packs_in_the_spreadsheet(client: AsyncClient) -> None:
    s = await _shop(client)
    owner = s["owner"]
    text = (
        "Item name,SKU,Barcode,Price,More barcodes,Packs\n"
        "Coal,CO-1,C-1,8,C-4; C-3,Box = 6 = C-6; Case = 60\n"
        "Geek Bar,GB-M,,20,M-2,\n"
        "Geek Bar,GB-T,,20,,Carton = 10 = C-2\n"
        "Bad,BD-1,,1,,Carton\n"
    )
    done = await _call(client, "POST", owner, "products/import", {"csv": text})
    assert (done["created"], done["updated"]) == (1, 2), done
    assert len(done["errors"]) == 1 and "Row 5" in done["errors"][0]

    async def rows() -> tuple[str, dict[str, dict[str, str]]]:
        out = await client.get(
            "/api/v1/products/export", headers={"Authorization": f"Bearer {owner['access_token']}"}
        )
        plain = out.text.lstrip("\ufeff")
        return plain, {r["SKU"]: r for r in csv.DictReader(io.StringIO(plain))}

    plain, found = await rows()
    assert (found["CO-1"]["More barcodes"], found["CO-1"]["Packs"]) == (
        "C-4; C-3",
        "Box = 6 = C-6; Case = 60",
    )
    assert found["GB-T"]["Packs"] == "Carton = 10 = C-2" and found["GB-M"]["More barcodes"] == "M-2"
    again = await _call(client, "POST", owner, "products/import", {"csv": plain})
    assert again["errors"] == [] and again["created"] == 0
    assert (await rows())[0] == plain
    # A row found by a carton's barcode changes that item, and keeps its own barcode.
    text = "Item name,Barcode,Price\nGeek Bar,C-2,21\n"
    await _call(client, "POST", owner, "products/import", {"csv": text})
    found = (await rows())[1]
    assert found["GB-T"]["Price"] == "21" and found["GB-T"]["Barcode"] == ""
