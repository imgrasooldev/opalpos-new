"""Modifiers, labels, more categories, typed prices, availability and named discounts."""

import csv
import io
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_business import add_user
from tests.test_offline import _device, _get, _items
from tests.test_offline_sales import _ready, _sale, _send
from tests.test_registers import _call
from tests.test_stock_ops import _shop

COAL = {"name": "Extra coal", "price": "1.50", "alternate_name": "Coal"}
HOSE = {"name": "Ice hose", "price": "3"}


async def _item(client: AsyncClient, owner: dict[str, str], name: str, **more: Any) -> dict[str, Any]:
    body = {"name": name, "age_restricted": False, "track_stock": False, "variants": [{"price": "20"}]}
    made: dict[str, Any] = await _call(client, "POST", owner, "products", body | more, 201)
    return made


async def _group(client: AsyncClient, owner: dict[str, str], name: str, **more: Any) -> dict[str, Any]:
    body = {"name": name, "modifiers": [COAL, HOSE]} | more
    made: dict[str, Any] = await _call(client, "POST", owner, "modifier-groups", body, 201)
    return made


async def _put(
    client: AsyncClient, owner: dict[str, str], product: dict[str, Any], **change: Any
) -> dict[str, Any]:
    """Save a product as the web does, or an older app that doesn't know the new fields."""
    keep = ("name", "category_id", "unit_id", "option_names", "age_restricted", "track_stock")
    body = {k: product[k] for k in keep}
    fields = ("id", "option_values", "price", "sku")
    body["variants"] = [{k: v[k] for k in fields} for v in product["variants"]]
    saved: dict[str, Any] = await _call(client, "PUT", owner, f"products/{product['id']}", body | change)
    return saved


async def test_modifier_groups(client: AsyncClient) -> None:
    s = await _shop(client)
    owner = s["owner"]
    group = await _group(client, owner, "Hookah extras", max_allowed=3)
    coal, hose = group["modifiers"]
    assert group["products"] == 0 and coal["price"] == "1.50" and hose["available"]
    await _call(client, "POST", owner, "modifier-groups", {"name": "hookah EXTRAS"}, 409)
    await _call(
        client, "POST", owner, "modifier-groups", {"name": "Bad", "min_required": 3, "max_allowed": 2}, 422
    )
    url = f"modifier-groups/{group['id']}"

    # The whole list: the hose goes first, the coal goes, mint is new. Left out: as it was.
    rows = [hose | {"price": "4"}, {"name": "Mint tip"}]
    changed = await _call(client, "PATCH", owner, url, {"name": "Extras", "modifiers": rows})
    assert [m["name"] for m in changed["modifiers"]] == ["Ice hose", "Mint tip"]
    assert changed["modifiers"][0]["id"] == hose["id"] and changed["modifiers"][0]["price"] == "4.00"
    assert changed["max_allowed"] is None
    same = await _call(client, "PATCH", owner, url, {"name": "Extras"})
    assert len(same["modifiers"]) == 2

    # One at a time.
    one = await _call(client, "POST", owner, f"{url}/modifiers", COAL, 201)
    await _call(client, "POST", owner, f"{url}/modifiers", COAL, 409)
    off = await _call(client, "PATCH", owner, f"{url}/modifiers/{one['id']}", COAL | {"available": False})
    assert off["available"] is False
    await _call(client, "DELETE", owner, f"{url}/modifiers/{hose['id']}", code=200)

    other = await _group(client, owner, "Bowl", modifiers=[{"name": "Clay"}])
    ids = [other["id"], group["id"]]
    ordered = await _call(client, "PUT", owner, "modifier-groups/order", {"ids": ids})
    assert [g["name"] for g in ordered] == ["Bowl", "Extras"]
    await _call(client, "PUT", owner, "modifier-groups/order", {"ids": ids[:1]}, 422)

    # On items: from the group, from the item, and on many at once.
    product = s["product"]
    on = await _call(client, "PUT", owner, f"{url}/products", {"add": [product["id"]]})
    assert on["products"] == 1
    got = await _call(client, "GET", owner, f"products/{product['id']}")
    assert got["modifier_group_ids"] == [group["id"]]
    kept = await _put(client, owner, product)
    assert kept["modifier_group_ids"] == [group["id"]]
    bulk = {"ids": [product["id"]], "action": "add_modifier_group", "value": other["id"]}
    assert (await _call(client, "POST", owner, "products/bulk", bulk))["changed"] == 1
    page = await _call(client, "GET", owner, f"products?modifier_group_id={other['id']}")
    assert page["total"] == 1
    hit = (await _call(client, "GET", owner, "variants?search=GB-M"))[0]
    assert [g["name"] for g in hit["modifier_groups"]] == ["Bowl", "Extras"]
    await _call(client, "POST", owner, "products/bulk", bulk | {"value": None}, 422)

    cashier = await add_user(client, owner, Role.Cashier)
    await _call(client, "POST", cashier, "modifier-groups", {"name": "No"}, 403)
    await _call(client, "DELETE", owner, url, code=200)
    left = await _call(client, "GET", owner, f"products/{product['id']}")
    assert left["modifier_group_ids"] == [other["id"]]


async def test_modifiers_on_a_sale(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main = s["owner"], s["main"]
    await _call(client, "POST", owner, "taxes", {"name": "Sales tax", "rate": "10"}, 201)
    extras = await _group(client, owner, "Extras", max_allowed=3)
    size = await _group(
        client, owner, "Bowl", min_required=1, max_allowed=1, modifiers=[{"name": "Clay"}, {"name": "Glass"}]
    )
    coal, hose = extras["modifiers"]
    clay, glass = size["modifiers"]
    groups = [extras["id"], size["id"]]
    hookah = await _item(client, owner, "Hookah", modifier_group_ids=groups, alternate_name="HK")
    variant = hookah["variants"][0]["id"]
    device = await _device(client, owner, main["id"])

    async def quote(picked: list[tuple[dict[str, Any], int]], expected: int = 200, **cart: Any) -> Any:
        line = {
            "variant_id": variant,
            "quantity": "2",
            "modifiers": [{"modifier_id": m["id"], "quantity": n} for m, n in picked],
        }
        return await _call(
            client, "POST", owner, "register/quote", {"lines": [line]} | cart, expected, device
        )

    assert "at least 1 from Bowl" in (await quote([], 422))["error"]["message"]
    await quote([(clay, 1), (glass, 1)], 422)  # one bowl only
    await quote([(clay, 1), (coal, 4)], 422)  # up to 3 extras
    await quote([(clay, 1), ({"id": s["mango"]["id"]}, 1)], 422)  # not one of its modifiers
    q = await quote([(clay, 1), (coal, 2)])
    [line] = q["lines"]
    assert line["unit_price"] == "23.00" and q["subtotal"] == "46.00" and q["total"] == "50.60"
    assert [(m["name"], m["quantity"], m["price"]) for m in line["modifiers"]] == [
        ("Extra coal", 2, "1.50"),
        ("Clay", 1, "0.00"),
    ]

    # Automatic discounts are on the item, not on what is added to it.
    offer = {"name": "Half off", "kind": "percent", "value": "50", "applies_to": "all"}
    made = await _call(client, "POST", owner, "offers", offer, 201)
    assert (await quote([(clay, 1), (coal, 2)]))["discount"] == "20.00"
    await _call(client, "DELETE", owner, f"offers/{made['id']}", code=200)

    # Sold, printed with the alternate names, and brought back.
    await _call(client, "PUT", owner, "settings/receipt", {"use_alternate_names": True})
    await _call(client, "POST", owner, "register/drawer/start", {"opening_cash": "0"}, device=device)
    picked = [{"modifier_id": clay["id"]}, {"modifier_id": coal["id"], "quantity": 2}]
    lines = [{"variant_id": variant, "quantity": "2", "modifiers": picked}]
    held = await _call(client, "POST", owner, "register/held", {"lines": lines}, 201, device)
    assert held["summary"] == "Hookah (Extra coal, Clay) x2"
    assert held["cart"]["lines"][0]["modifiers"][1] == {"modifier_id": coal["id"], "quantity": 2}
    pay = {"payments": [{"method": "cash", "amount": "50.60"}]}
    sale = await _call(client, "POST", owner, "register/sales", {"lines": lines} | pay, 201, device)
    [sold] = sale["lines"]
    assert sold["product_name"] == "Hookah" and sold["receipt_name"] == "HK"
    assert sold["modifiers"][0]["receipt_name"] == "Coal" and sale["receipt"]["use_alternate_names"]

    back = {
        "lines": [{"line_id": sold["id"], "quantity": "1"}],
        "payments": [{"method": "cash", "amount": "25.30"}],
    }
    ret = await _call(client, "POST", owner, f"register/sales/{sale['id']}/return", back, 201, device)
    assert ret["lines"][0]["modifiers"] == sold["modifiers"]

    report = await _call(client, "GET", owner, "reports/sales")
    assert {m["name"]: (m["quantity"], m["amount"]) for m in report["modifiers"]} == {
        "Extra coal": ("2.000", "3.00"),
        "Clay": ("1.000", "0.00"),
    }

    # Sold out: can't be added; when nothing is left to pick, the item still sells.
    url = f"modifier-groups/{size['id']}/modifiers"
    await _call(client, "PATCH", owner, f"{url}/{clay['id']}", {"name": "Clay", "available": False})
    await quote([(clay, 1)], 409)
    await _call(client, "PATCH", owner, f"{url}/{glass['id']}", {"name": "Glass", "available": False})
    await quote([])


async def test_typed_price_availability_and_age(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango, mint = s["owner"], s["main"], s["mango"], s["mint"]
    device = await _device(client, owner, main["id"])

    async def quote(variant: str, expected: int = 200, **line: Any) -> Any:
        body = {"lines": [{"variant_id": variant, "quantity": "1"} | line]}
        return await _call(client, "POST", owner, "register/quote", body, expected, device)

    gift = await _item(client, owner, "Repair", price_type="variable", variants=[{"price": "0"}])
    fee = gift["variants"][0]["id"]
    assert gift["price_type"] == "variable"
    assert (await quote(fee, 422))["error"]["code"] == "price_needed"
    assert (await quote(fee, price="12.50"))["total"] == "12.50"
    await quote(fee, 422, price="0")
    assert (await quote(mango["id"], 422, price="1"))["error"]["code"] == "fixed_price"
    # Without a price of its own it can still be brought back from the archive.
    await _call(client, "POST", owner, "products/bulk", {"ids": [gift["id"]], "action": "archive"})
    again = await _call(client, "POST", owner, "products/bulk", {"ids": [gift["id"]], "action": "activate"})
    assert again == {"changed": 1, "unpriced": 0, "only_location": 0}

    # By weight: needs a unit that can be split.
    await _call(client, "POST", owner, "products", {"name": "Leaf", "price_type": "per_unit"}, 422)
    units = await _call(client, "GET", owner, "units")
    gram = next(u for u in units if u["allow_decimal"])
    leaf = await _item(client, owner, "Leaf", price_type="per_unit", unit_id=gram["id"])
    assert leaf["price_type"] == "per_unit"
    assert (await quote(leaf["variants"][0]["id"], quantity="0.5"))["total"] == "10.00"

    # Switched off by hand, and by itself when none are left.
    await _call(client, "PUT", owner, f"variants/{mango['id']}/availability", {"available": False}, 200)
    assert (await quote(mango["id"], 409))["error"]["code"] == "not_available"
    await quote(mint["id"])
    page = await _call(client, "GET", owner, "products?stock=unavailable")
    assert [r["name"] for r in page["items"]] == ["Geek Bar"] and page["items"][0]["available"]
    # An older app saves the item without knowing about it: still off.
    assert not (await _put(client, owner, s["product"]))["variants"][0]["available"]
    ids = {"ids": [s["product"]["id"]]}
    await _call(client, "POST", owner, "products/bulk", ids | {"action": "available"})
    await quote(mango["id"])
    auto = await _item(
        client, owner, "Lighter", track_stock=True, auto_availability=True, variants=[{"price": "2"}]
    )
    lighter = auto["variants"][0]["id"]
    assert (await quote(lighter, 409))["error"]["message"] == "Lighter is sold out."
    hit = (await _call(client, "GET", owner, f"variants?search=Lighter&branch_id={main['id']}"))[0]
    assert hit["available"] is False

    # Not on the POS, but still found elsewhere.
    await _call(client, "POST", owner, "products/bulk", ids | {"action": "hide_on_pos"})
    assert await _call(client, "GET", owner, "variants?search=Geek&on_pos=true") == []
    assert len(await _call(client, "GET", owner, "variants?search=Geek")) == 2
    quick = await _call(client, "GET", owner, "register/quick-items", device=device)
    assert "Geek Bar" not in {h["product_name"] for h in quick}

    # An item with an age of its own.
    papers = await _item(client, owner, "Papers", age_restricted=True, minimum_age=18)
    young = papers["variants"][0]["id"]
    assert (await quote(young))["minimum_age"] == 18
    both = {"lines": [{"variant_id": v, "quantity": "1"} for v in (young, mint["id"])]}
    assert (await _call(client, "POST", owner, "register/quote", both, device=device))["minimum_age"] == 21
    buyer = await _call(client, "POST", owner, "customers", {"first_name": "Ann"}, 201)
    birth = "2007-06-01"  # 19
    body = {
        "lines": [{"variant_id": young, "quantity": "1"}],
        "customer_id": buyer["id"],
        "payments": [{"method": "card", "amount": "20"}],
        "age": {"method": "entered", "birth_date": birth},
    }
    await _call(client, "POST", owner, "register/sales", body, 201, device)
    # Old enough for papers doesn't make them a known 21+ customer.
    q = await _call(
        client, "POST", owner, "register/quote", both | {"customer_id": buyer["id"]}, device=device
    )
    assert q["needs_age_check"]
    vape = body | {"lines": [{"variant_id": mint["id"], "quantity": "1"}]}
    await _call(client, "POST", owner, "register/sales", vape, 422, device)


async def test_categories_labels_and_reports(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, product = s["owner"], s["main"], s["product"]
    device = await _device(client, owner, main["id"])
    sale_cat = await _call(client, "POST", owner, "categories", {"name": "Clearance shelf"}, 201)
    label = await _call(client, "POST", owner, "labels", {"name": "Staff pick", "show_in_reports": True}, 201)
    quiet = await _call(client, "POST", owner, "labels", {"name": "Checked"}, 201)

    # In two categories: found under both, and a category offer covers it.
    more = [sale_cat["id"], product["category_id"]]
    saved = await _put(
        client, owner, product, more_category_ids=more, label_ids=[label["id"], quiet["id"]], color="#ff0000"
    )
    assert saved["more_category_ids"] == [sale_cat["id"]] and saved["color"] == "#FF0000"
    assert (await _put(client, owner, product))["label_ids"] == sorted([label["id"], quiet["id"]])
    counts = {c["name"]: c["products"] for c in await _call(client, "GET", owner, "categories")}
    assert counts == {"Clearance shelf": 1, "Disposables": 1}
    for query in (f"category_id={sale_cat['id']}", f"label_id={label['id']}"):
        assert (await _call(client, "GET", owner, f"products?{query}"))["total"] == 1
    offer = {"name": "Clear", "kind": "percent", "value": "10", "applies_to": "categories"}
    await _call(client, "POST", owner, "offers", offer | {"target_ids": [sale_cat["id"]]}, 201)
    cart = {"lines": [{"variant_id": s["mango"]["id"], "quantity": "1"}]}
    q = await _call(client, "POST", owner, "register/quote", cart, device=device)
    assert q["discount"] == "2.00"

    order = [s["category"]["id"], sale_cat["id"]]
    rows = await _call(client, "PUT", owner, "categories/order", {"ids": order})
    assert [c["id"] for c in rows] == order
    await _call(client, "PUT", owner, "categories/order", {"ids": order[:1]}, 422)

    # Money that isn't the shop's stays out of net sales, but is in what was collected.
    card = await _item(client, owner, "Gift card", is_revenue=False)
    cart["lines"].append({"variant_id": card["variants"][0]["id"], "quantity": "1"})
    body = cart | {"payments": [{"method": "card", "amount": "38"}]}
    body |= {"age": {"method": "entered", "birth_date": "1990-01-01"}}
    await _call(client, "POST", owner, "register/sales", body, 201, device)
    report = await _call(client, "GET", owner, "reports/sales")
    total = report["current"]
    assert (total["net"], total["non_revenue"], total["collected"]) == ("18.00", "20.00", "38.00")
    assert [i["name"] for i in report["items"]] == ["Geek Bar · Mango"]
    assert [(r["name"], r["net"]) for r in report["labels"]] == [("Staff pick", "18.00")]

    await _call(client, "DELETE", owner, f"labels/{label['id']}", code=200)
    await _call(client, "DELETE", owner, f"categories/{sale_cat['id']}", code=200)
    left = await _call(client, "GET", owner, f"products/{product['id']}")
    assert left["label_ids"] == [quiet["id"]] and left["more_category_ids"] == []


async def test_named_discounts(client: AsyncClient) -> None:
    owner = (await _shop(client))["owner"]
    made = await _call(client, "POST", owner, "discounts", {"name": "Military", "value": "10"}, 201)
    assert made["kind"] == "percent"
    await _call(client, "POST", owner, "discounts", {"name": "military", "value": "5"}, 409)
    await _call(client, "POST", owner, "discounts", {"name": "Too much", "value": "101"}, 422)
    url = f"discounts/{made['id']}"
    changed = await _call(client, "PATCH", owner, url, {"name": "Military", "kind": "amount", "value": "5"})
    assert changed["value"] == "5.00"
    cashier = await add_user(client, owner, Role.Cashier)
    assert len(await _call(client, "GET", cashier, "discounts")) == 1
    await _call(client, "DELETE", owner, url, code=200)
    assert await _call(client, "GET", owner, "discounts") == []


async def test_other_shops_cant_use_them(client: AsyncClient) -> None:
    from tests.test_auth import register

    s = await _shop(client)
    group = await _group(client, s["owner"], "Extras")
    label = await _call(client, "POST", s["owner"], "labels", {"name": "Mine"}, 201)
    other = await register(
        client, email="other@example.com", username="other", phone="2125550199", business_name="Other shop"
    )
    url = f"modifier-groups/{group['id']}"
    await _call(client, "GET", other, url, code=404)
    await _call(client, "PATCH", other, url, {"name": "Taken"}, 404)
    await _call(client, "DELETE", other, url, code=404)
    await _call(client, "PATCH", other, f"{url}/modifiers/{group['modifiers'][0]['id']}", COAL, 404)
    await _call(client, "PATCH", other, f"labels/{label['id']}", {"name": "Taken"}, 404)
    await _call(client, "PUT", other, f"variants/{s['mango']['id']}/availability", {"available": False}, 404)
    item = {"name": "X", "variants": [{"price": "1"}]}
    await _call(client, "POST", other, "products", item | {"modifier_group_ids": [group["id"]]}, 404)
    await _call(client, "POST", other, "products", item | {"label_ids": [label["id"]]}, 404)
    mine = await _group(client, other, "Mine")
    add = {"add": [s["product"]["id"]]}
    await _call(client, "PUT", other, f"modifier-groups/{mine['id']}/products", add, 404)


async def test_spreadsheet_columns(client: AsyncClient) -> None:
    owner = (await _shop(client))["owner"]
    await _group(client, owner, "Extras")
    text = (
        "Item name,SKU,Price,Alternate name,More categories,Labels,Modifier groups,Price type,Show on POS,"
        "Available,Automatic availability,Revenue,Minimum age,Colour\n"
        "Hookah,HK-1,40,HK,Gifts; New in,Staff pick,extras,variable,no,no,yes,no,18,#3056d3\n"
        "Bad,BD-1,1,,,,Nothing here,,,,,,,\n"
        "Geek Bar,GB-M,20,GB,,Staff pick,,,,no,,,,\n"
    )
    done = await _call(client, "POST", owner, "products/import", {"csv": text})
    assert (done["created"], done["updated"]) == (1, 1)
    assert done["errors"] == ['Row 3: There is no modifier group called "Nothing here"']
    out = await client.get(
        "/api/v1/products/export", headers={"Authorization": f"Bearer {owner['access_token']}"}
    )
    rows = {r["SKU"]: r for r in csv.DictReader(io.StringIO(out.text.lstrip("\ufeff")))}
    hookah = rows["HK-1"]
    assert hookah["More categories"] == "Gifts; New in" and hookah["Modifier groups"] == "Extras"
    assert (hookah["Price type"], hookah["Show on POS"], hookah["Revenue"]) == ("variable", "no", "no")
    assert (hookah["Minimum age"], hookah["Colour"]) == ("18", "#3056D3")
    assert rows["GB-M"]["Available"] == "no" and rows["GB-T"]["Available"] == "yes"
    assert rows["GB-M"]["Alternate name"] == "GB" and rows["GB-M"]["Labels"] == "Staff pick"
    # What comes out goes back in unchanged.
    back = await _call(client, "POST", owner, "products/import", {"csv": out.text.lstrip("\ufeff")})
    assert back["errors"] == [] and back["created"] == 0


async def test_offline_data_and_sale(client: AsyncClient) -> None:
    s = await _ready(client)
    owner, device, product = s["owner"], s["device"], s["product"]
    before = await _get(client, device)
    group = await _group(client, owner, "Extras")
    coal = group["modifiers"][0]
    await _call(client, "POST", owner, "discounts", {"name": "Military", "value": "10"}, 201)
    middle = (await _get(client, device))["data"]
    # A new group alone doesn't make the device download every item again.
    assert middle["items"] == before["data"]["items"]
    assert middle["modifier_groups"][0]["modifiers"][0]["name"] == "Extra coal"
    assert middle["discounts"][0]["name"] == "Military"
    ids = {"add": [product["id"]]}
    await _call(client, "PUT", owner, f"modifier-groups/{group['id']}/products", ids)
    after = (await _get(client, device))["data"]
    assert after["items"] != middle["items"]
    item = (await _items(client, device, [product["id"]]))["Geek Bar"]
    assert item["modifier_group_ids"] == [group["id"]] and item["price_type"] == "fixed"
    assert item["show_on_pos"] and item["variants"][0]["available"]
    assert item["version"] in {i["version"] for i in after["items"]}

    # Two mangos with an extra coal each: $21.50 x 2 + 10% tax.
    added = [{"modifier_id": coal["id"], "name": "Extra coal", "price": "1.50"}]
    sale = _sale(s, taxes=[{"name": "Sales tax", "amount": "4.30"}], total="47.30")
    sale["lines"][0] |= {"unit_price": "21.50", "tax": "4.30", "modifiers": added}
    [saved] = await _send(client, device, sale)
    assert saved["status"] == "saved" and saved["review"] == [], saved
    kept = await _call(client, "GET", owner, f"sales/{sale['id']}")
    assert kept["lines"][0]["modifiers"][0]["name"] == "Extra coal"

    # More added than the item costs with it: the numbers can't be right.
    wrong = _sale(s, receipt="C1-000002")
    wrong["lines"][0] |= {"modifiers": [added[0] | {"price": "21"}]}
    [refused] = await _send(client, device, wrong)
    assert (refused["status"], refused["reason"]) == ("refused", "wrong_total")


PNG = "data:image/png;base64,iVBORw0KGgo="


async def test_variation_picture_age_and_shelf(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, product = s["owner"], s["main"], s["product"]
    device = await _device(client, owner, main["id"])
    mango, mint = (
        {k: v[k] for k in ("id", "option_values", "price", "sku", "cost")} for v in (s["mango"], s["mint"])
    )
    more = {"age_restricted": True, "image": PNG, "thumbnail": PNG, "shelves": {main["id"]: "A2 / 1 / 3"}}
    before = await _get(client, device)
    saved = await _put(client, owner, product, age_restricted=False, variants=[mango | more, mint])
    one, two = saved["variants"]
    assert one["age_restricted"] and one["image"] == PNG and one["shelves"] == more["shelves"]
    assert not two["age_restricted"] and two["image"] is None and one["stock"][main["id"]] == "10.000"

    # Only the variation asks for an ID.
    for variant, needed in ((mango, True), (mint, False)):
        cart = {"lines": [{"variant_id": variant["id"], "quantity": "1"}]}
        q = await _call(client, "POST", owner, "register/quote", cart, device=device)
        assert q["needs_age_check"] is needed and q["lines"][0]["age_restricted"] is needed
    hits = {h["sku"]: h for h in await _call(client, "GET", owner, "variants?search=Geek")}
    assert hits["GB-M"]["thumbnail"] == PNG and hits["GB-M"]["age_restricted"]
    assert hits["GB-T"]["thumbnail"] is None and not hits["GB-T"]["age_restricted"]
    assert (await _call(client, "GET", owner, "products"))["items"][0]["age_restricted"]
    stock = await _call(client, "GET", owner, f"inventory?branch_id={main['id']}")
    assert {r["sku"]: r["bin_location"] for r in stock["items"]} == {"GB-M": "A2 / 1 / 3", "GB-T": None}

    # The register hears of it, a new picture alone too.
    after = await _get(client, device, before["version"])
    assert after["data"]["items"] != before["data"]["items"]
    item = (await _items(client, device, [product["id"]]))["Geek Bar"]
    assert [(v["age_restricted"], v["thumbnail"]) for v in item["variants"]] == [(True, PNG), (False, None)]
    jpg = {"image": "data:image/jpeg;base64,/9j/4AAQ", "thumbnail": "data:image/jpeg;base64,/9j/4AAQ"}
    await _put(client, owner, saved, variants=[mango | jpg, mint])
    assert (await _get(client, device))["version"] != after["version"]

    # An older app doesn't know them: kept. Null takes the picture off, an empty shelf the shelf.
    kept = (await _put(client, owner, saved))["variants"][0]
    assert kept["age_restricted"] and kept["image"] == jpg["image"] and kept["shelves"] == more["shelves"]
    bare = {"image": None, "shelves": {main["id"]: ""}}
    gone = (await _put(client, owner, saved, variants=[mango | bare, mint]))["variants"][0]
    assert gone["image"] is None and gone["thumbnail"] is None and gone["shelves"] == {}
    await _put_bad(client, owner, saved, mango | {"image": "https://example.com/a.png"}, mint)

    await _call(client, "POST", owner, "products/bulk", {"ids": [product["id"]], "action": "age_off"})
    left = await _call(client, "GET", owner, f"products/{product['id']}")
    assert not any(v["age_restricted"] for v in left["variants"])

    # In a spreadsheet: yes on some rows only.
    text = "Item name,Option 1 name,Option 1 value,SKU,Price,Age restricted\n"
    text += "Kit,Type,Vape,K-1,5,yes\nKit,Type,Case,K-2,5,no\n"
    await _call(client, "POST", owner, "products/import", {"csv": text})
    kits = {h["sku"]: h["age_restricted"] for h in await _call(client, "GET", owner, "variants?search=Kit")}
    assert kits == {"K-1": True, "K-2": False}


async def _put_bad(
    client: AsyncClient, owner: dict[str, str], product: dict[str, Any], *variants: dict[str, Any]
) -> None:
    body = {"name": product["name"], "option_names": product["option_names"], "variants": list(variants)}
    await _call(client, "PUT", owner, f"products/{product['id']}", body, 422)


async def test_starting_stock_with_cost_and_note(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mint = s["owner"], s["main"], s["mint"]
    had, cost = Decimal(mint["stock"][main["id"]]), Decimal(mint["cost"])
    assert had > 0
    line = {"variant_id": mint["id"], "quantity": "5", "unit_cost": "7.25", "note": "Back shelf"}
    body = {"branch_id": main["id"], "reason": "initial", "note": "Opening", "lines": [line]}
    await _call(client, "POST", owner, "inventory/adjust", body)
    after = (await _call(client, "GET", owner, f"products/{s['product']['id']}"))["variants"][1]
    # The average of what was there and what came, as with a purchase order.
    average = (had * cost + 5 * Decimal("7.25")) / (had + 5)
    assert Decimal(after["cost"]) == average.quantize(Decimal("0.01"), ROUND_HALF_UP)
    assert Decimal(after["stock"][main["id"]]) == had + 5
    row = (await _call(client, "GET", owner, f"inventory/history?variant_id={mint['id']}"))["items"][0]
    assert (row["reason"], row["note"], row["change"]) == ("initial", "Back shelf", "5.000")

    # Nothing there yet: what was paid now.
    new = {"name": "Coil", "variants": [{"price": "9"}]}
    coil = (await _call(client, "POST", owner, "products", new, 201))["variants"][0]
    lines = [{"variant_id": coil["id"], "quantity": "3", "unit_cost": "4.10"}]
    await _call(client, "POST", owner, "inventory/adjust", body | {"lines": lines})
    hit = (await _call(client, "GET", owner, "products?search=Coil"))["items"][0]
    saved = (await _call(client, "GET", owner, f"products/{hit['id']}"))["variants"][0]
    assert saved["cost"] == "4.10"
    # What was lost has no purchase price.
    await _call(client, "POST", owner, "inventory/adjust", body | {"reason": "lost"}, 422)


async def test_add_an_item_in_one_go(client: AsyncClient) -> None:
    """The quantity at each location and the shelf come with the item itself."""
    s = await _shop(client)
    owner, main = s["owner"], s["main"]
    where = {"stock": {main["id"]: "6"}, "shelves": {main["id"]: "B1 / 2"}}
    names = ("Mango", "Grape")
    variants = [{"option_values": [n], "price": "20", "cost": "12", **where} for n in names]
    body = {"name": "One Go", "option_names": ["Flavor"], "variants": variants}
    made = (await _call(client, "POST", owner, "products", body, 201))["variants"]
    assert [v["stock"][main["id"]] for v in made] == ["6.000", "6.000"]
    assert [v["shelves"][main["id"]] for v in made] == ["B1 / 2", "B1 / 2"]
    rows = (await _call(client, "GET", owner, f"inventory/history?variant_id={made[0]['id']}"))["items"]
    assert [(r["reason"], r["change"]) for r in rows] == [("initial", "6.000")]
