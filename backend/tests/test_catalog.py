"""Items and inventory: setup lists, products with variants, stock changes, import / export."""

from decimal import Decimal
from typing import Any

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_auth import register
from tests.test_business import add_user, bearer

API = "/api/v1"


async def _branch(client: AsyncClient, owner: dict[str, str]) -> str:
    branches = (await client.get(f"{API}/branches", headers=bearer(owner))).json()
    return str(branches[0]["id"])


async def _post(
    client: AsyncClient, who: dict[str, str], path: str, body: dict[str, Any], code: int = 201
) -> Any:
    response = await client.post(f"{API}/{path}", json=body, headers=bearer(who))
    assert response.status_code == code, response.text
    return response.json()


async def test_setup_lists(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)

    units = (await client.get(f"{API}/units", headers=h)).json()
    assert [u["abbreviation"] for u in units] == ["pcs", "ml", "g", "oz"]

    eliquids = await _post(client, owner, "categories", {"name": "E-liquids", "color": "#3056d3"})
    assert eliquids["color"] == "#3056D3"
    salt = await _post(client, owner, "categories", {"name": "Salt nic", "parent_id": eliquids["id"]})
    # Only one level of sub-categories.
    await _post(client, owner, "categories", {"name": "Deeper", "parent_id": salt["id"]}, 422)
    # Same name under another parent is fine; same name twice at one level is not.
    await _post(client, owner, "categories", {"name": "Salt nic"})
    await _post(client, owner, "categories", {"name": "salt NIC", "parent_id": eliquids["id"]}, 409)

    brand = await _post(client, owner, "brands", {"name": "Naked 100", "note": "Distributor: VapeWholesale"})
    await _post(client, owner, "brands", {"name": "naked 100"}, 409)
    renamed = await client.patch(f"{API}/brands/{brand['id']}", json={"name": "Naked100"}, headers=h)
    assert renamed.json()["name"] == "Naked100"

    flavor = await _post(client, owner, "item-options", {"name": "Flavor", "values": ["Mango", "Mint"]})
    assert flavor["values"] == ["Mango", "Mint"]
    await _post(client, owner, "item-options", {"name": "Size", "values": ["30ml", "30ML"]}, 422)

    wholesale = await _post(client, owner, "price-lists", {"name": "Wholesale"})
    assert wholesale["items"] == 0 and wholesale["is_active"] is True

    # Deleting a parent category keeps its children (they move to the top level).
    gone = await client.delete(f"{API}/categories/{eliquids['id']}", headers=h)
    assert gone.status_code == 200
    left = {c["name"]: c for c in (await client.get(f"{API}/categories", headers=h)).json()}
    assert left["Salt nic"]["parent_id"] is None


async def test_products_variants_and_stock(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    branch = await _branch(client, owner)
    category = await _post(client, owner, "categories", {"name": "Disposables"})
    child = await _post(client, owner, "categories", {"name": "5000 puffs", "parent_id": category["id"]})
    wholesale = await _post(client, owner, "price-lists", {"name": "Wholesale"})

    simple = await _post(
        client,
        owner,
        "products",
        {
            "name": "Zippo lighter",
            "age_restricted": False,
            "variants": [{"sku": "ZIP-1", "barcode": "041689000011", "price": "24.99", "cost": "12.5"}],
        },
    )
    assert simple["variants"][0]["name"] == "" and simple["variants"][0]["cost"] == "12.50"

    vape = await _post(
        client,
        owner,
        "products",
        {
            "name": "Geek Bar Pulse",
            "category_id": child["id"],
            "option_names": ["Flavor"],
            "variants": [
                {
                    "option_values": ["Mango"],
                    "sku": "GB-MANGO",
                    "price": "19.99",
                    "cost": "9.00",
                    "volume_ml": "16",
                    "reorder_point": "5",
                    "stock": {branch: "12"},
                    "prices": {wholesale["id"]: "14.00"},
                },
                {"option_values": ["Mint"], "sku": "GB-MINT", "price": "19.99", "stock": {branch: "3"}},
            ],
        },
    )
    assert vape["age_restricted"] is True and vape["tax_ids"] is None
    mango, mint = vape["variants"]
    assert Decimal(mango["stock"][branch]) == 12 and Decimal(mango["prices"][wholesale["id"]]) == 14

    # Rules: SKU unique in the shop, options need a value each, no options = one variant.
    await _post(
        client, owner, "products", {"name": "Copy", "variants": [{"sku": "gb-mango", "price": "1"}]}, 409
    )
    await _post(
        client,
        owner,
        "products",
        {"name": "Bad", "option_names": ["Flavor"], "variants": [{"option_values": [], "price": "1"}]},
        422,
    )
    await _post(client, owner, "products", {"name": "Two", "variants": [{"price": "1"}, {"price": "2"}]}, 422)

    # Find by name words, SKU or barcode (a scan).
    hits = (await client.get(f"{API}/variants", params={"search": "041689000011"}, headers=h)).json()
    assert hits[0]["product_name"] == "Zippo lighter"
    hits = (
        await client.get(f"{API}/variants", params={"search": "pulse geek", "branch_id": branch}, headers=h)
    ).json()
    assert [(x["variant_name"], Decimal(x["stock"])) for x in hits] == [("Mango", 12), ("Mint", 3)]
    hits = (await client.get(f"{API}/variants", params={"search": "geek mango"}, headers=h)).json()
    assert [x["variant_name"] for x in hits] == ["Mango"]

    # List: search, category (includes sub-categories), low stock, totals.
    page = (await client.get(f"{API}/products", headers=h)).json()
    assert page["total"] == 2
    row = next(r for r in page["items"] if r["name"] == "Geek Bar Pulse")
    assert row["variants"] == 2 and Decimal(row["stock"]) == 15 and row["low_stock"] is False
    by_parent = (
        await client.get(f"{API}/products", params={"category_id": category["id"]}, headers=h)
    ).json()
    assert [r["name"] for r in by_parent["items"]] == ["Geek Bar Pulse"]
    by_sku = (await client.get(f"{API}/products", params={"search": "zip-1"}, headers=h)).json()
    assert [r["name"] for r in by_sku["items"]] == ["Zippo lighter"]

    # Stock adjustments: received adds, damaged removes, recount sets.
    adjust = f"{API}/inventory/adjust"
    received = await client.post(
        adjust,
        json={
            "branch_id": branch,
            "reason": "received",
            "lines": [{"variant_id": mint["id"], "quantity": "10"}],
        },
        headers=h,
    )
    assert received.status_code == 200, received.text
    await client.post(
        adjust,
        json={
            "branch_id": branch,
            "reason": "damaged",
            "note": "Leaking",
            "lines": [{"variant_id": mango["id"], "quantity": "8"}],
        },
        headers=h,
    )
    half = await client.post(
        adjust,
        json={
            "branch_id": branch,
            "reason": "recount",
            "lines": [{"variant_id": mint["id"], "quantity": "2.5"}],
        },
        headers=h,
    )
    assert half.status_code == 422  # "Piece" is counted in whole numbers.
    await client.post(
        adjust,
        json={
            "branch_id": branch,
            "reason": "recount",
            "lines": [{"variant_id": mint["id"], "quantity": "11"}],
        },
        headers=h,
    )
    low = (await client.get(f"{API}/products", params={"stock": "low"}, headers=h)).json()
    assert [r["name"] for r in low["items"]] == ["Geek Bar Pulse"]  # Mango: 4 left, alert at 5

    stock = (await client.get(f"{API}/inventory", params={"branch_id": branch}, headers=h)).json()
    levels = {(r["product_name"], r["variant_name"]): r for r in stock["items"]}
    assert Decimal(levels[("Geek Bar Pulse", "Mango")]["on_hand"]) == 4
    assert levels[("Geek Bar Pulse", "Mango")]["low"] is True
    assert Decimal(levels[("Geek Bar Pulse", "Mint")]["on_hand"]) == 11
    summary = (await client.get(f"{API}/inventory/summary", headers=h)).json()
    assert summary["low_stock"] == 1 and Decimal(summary["value_at_cost"]) == 36  # 4 x $9

    history = (
        await client.get(f"{API}/inventory/history", params={"variant_id": mint["id"]}, headers=h)
    ).json()
    assert [(r["reason"], Decimal(r["change"])) for r in history["items"]] == [
        ("recount", Decimal(-2)),
        ("received", Decimal(10)),
        ("initial", Decimal(3)),
    ]
    assert history["items"][0]["user"] == "Owner One"

    # Edit: drop Mint, add Blue Razz with its own starting stock; Mango keeps its stock.
    edited = await client.put(
        f"{API}/products/{vape['id']}",
        json={
            "name": "Geek Bar Pulse",
            "category_id": child["id"],
            "option_names": ["Flavor"],
            "variants": [
                {"id": mango["id"], "option_values": ["Mango"], "sku": "GB-MANGO", "price": "21.99"},
                {"option_values": ["Blue Razz"], "price": "21.99", "stock": {branch: "6"}},
            ],
        },
        headers=h,
    )
    assert edited.status_code == 200, edited.text
    variants = edited.json()["variants"]
    assert [v["name"] for v in variants] == ["Mango", "Blue Razz"]
    assert Decimal(variants[0]["stock"][branch]) == 4 and Decimal(variants[1]["stock"][branch]) == 6

    # Bulk archive hides it from the active list.
    done = await client.post(
        f"{API}/products/bulk", json={"ids": [vape["id"]], "action": "archive"}, headers=h
    )
    assert done.json() == {"changed": 1, "unpriced": 0, "only_location": 0}
    active = (await client.get(f"{API}/products", headers=h)).json()
    assert [r["name"] for r in active["items"]] == ["Zippo lighter"]
    archived = (await client.get(f"{API}/products", params={"status": "archived"}, headers=h)).json()
    assert [r["name"] for r in archived["items"]] == ["Geek Bar Pulse"]


async def test_permissions_and_isolation(client: AsyncClient) -> None:
    owner = await register(client)
    product = await _post(
        client, owner, "products", {"name": "Juul pods", "variants": [{"price": "15.99", "cost": "8"}]}
    )
    cashier = await add_user(client, owner, Role.Cashier)

    # Cashiers see items and stock but not what the shop paid, and can't change them.
    seen = await client.get(f"{API}/products/{product['id']}", headers=bearer(cashier))
    assert seen.status_code == 200 and seen.json()["variants"][0]["cost"] is None
    await _post(client, cashier, "products", {"name": "X", "variants": [{"price": "1"}]}, 403)
    await _post(client, cashier, "brands", {"name": "X"}, 403)
    adjust = await client.post(
        f"{API}/inventory/adjust",
        json={
            "branch_id": await _branch(client, owner),
            "reason": "received",
            "lines": [{"variant_id": product["variants"][0]["id"], "quantity": "1"}],
        },
        headers=bearer(cashier),
    )
    assert adjust.status_code == 403
    assert (await client.get(f"{API}/inventory/summary", headers=bearer(cashier))).json()[
        "value_at_cost"
    ] is None

    other = await register(
        client,
        business_name="Other Shop",
        username="other.owner",
        email="other@example.com",
        phone="2025550199",
    )
    assert (await client.get(f"{API}/products/{product['id']}", headers=bearer(other))).status_code == 404
    assert (await client.get(f"{API}/products", headers=bearer(other))).json()["total"] == 0
    hits = await client.get(f"{API}/variants", params={"search": "juul"}, headers=bearer(other))
    assert hits.json() == []


async def test_import_and_export(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    branch = (await client.get(f"{API}/branches", headers=h)).json()[0]
    csv = (
        "Item name,Option 1 name,Option 1 value,SKU,Barcode,Price,Cost,Category,Brand,Reorder point,"
        f"Age restricted,Stock: {branch['name']}\n"
        "Elf Bar BC5000,Flavor,Blue Razz,ELF-BR,,17.99,8.50,Disposables,Elf Bar,4,yes,20\n"
        "Elf Bar BC5000,Flavor,Watermelon,ELF-WM,,17.99,8.50,Disposables,Elf Bar,4,yes,2\n"
        "Rolling papers,,,RAW-1,716165177357,$2.49,,Accessories,RAW,,no,100\n"
        ",,,,,1.00,,,,,,\n"
        "Broken,,,BRK-1,,abc,,,,,,\n"
    )
    result = await client.post(f"{API}/products/import", json={"csv": csv}, headers=h)
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["created"] == 2 and body["updated"] == 0
    assert body["errors"] == ["Row 5: Item name is empty", "Row 6: Price must be a number"]
    categories = {c["name"] for c in (await client.get(f"{API}/categories", headers=h)).json()}
    assert categories == {"Disposables", "Accessories"}

    # Same SKUs again: prices and counts are updated, nothing new is made.
    again = "Item name,SKU,Price,Stock\nElf Bar BC5000,ELF-WM,18.99,9\nRolling papers,RAW-1,2.99,100\n"
    second = (await client.post(f"{API}/products/import", json={"csv": again}, headers=h)).json()
    assert second == {"created": 0, "updated": 2, "errors": []}
    hits = (await client.get(f"{API}/variants", params={"search": "ELF-WM"}, headers=h)).json()
    assert Decimal(hits[0]["price"]) == Decimal("18.99") and Decimal(hits[0]["stock"]) == 9

    exported = await client.get(f"{API}/products/export", headers=h)
    assert exported.status_code == 200 and exported.headers["content-type"].startswith("text/csv")
    lines = exported.text.lstrip("﻿").splitlines()
    assert (
        lines[0].startswith("Item name,Option 1 name,Option 1 value")
        and f"Stock: {branch['name']}" in lines[0]
    )
    assert len(lines) == 4
    assert "Elf Bar BC5000,Flavor,Watermelon" in lines[2] and lines[2].endswith(",9")


async def test_location_price_list(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    main = await _branch(client, owner)
    uptown = await _post(client, owner, "branches", {"name": "Uptown"})
    premium = await _post(client, owner, "price-lists", {"name": "Premium"})
    other = await register(
        client,
        business_name="Other Shop",
        username="other.owner",
        email="other@example.com",
        phone="2025550199",
    )
    theirs = await _post(client, other, "price-lists", {"name": "Theirs"})

    await _post(
        client,
        owner,
        "products",
        {
            "name": "Geek Bar Pulse",
            "option_names": ["Flavor"],
            "variants": [
                {
                    "option_values": ["Mango"],
                    "sku": "GB-M",
                    "price": "19.99",
                    "prices": {premium["id"]: "22.99"},
                },
                {"option_values": ["Mint"], "sku": "GB-T", "price": "19.99"},
            ],
        },
    )

    # Only the shop's own price lists.
    bad = await client.patch(
        f"{API}/branches/{uptown['id']}", json={"price_list_id": theirs["id"]}, headers=h
    )
    assert bad.status_code == 404
    set_it = await client.patch(
        f"{API}/branches/{uptown['id']}", json={"price_list_id": premium["id"]}, headers=h
    )
    assert set_it.status_code == 200 and set_it.json()["price_list_id"] == premium["id"]
    lists = (await client.get(f"{API}/price-lists", headers=h)).json()
    assert lists[0]["branch_ids"] == [uptown["id"]]
    assert lists[0]["locations"] == ["Uptown"]

    async def prices(branch: str | None) -> dict[str, tuple[str, str]]:
        params = {"search": "geek"} | ({"branch_id": branch} if branch else {})
        hits = (await client.get(f"{API}/variants", params=params, headers=h)).json()
        return {x["variant_name"]: (x["price"], x["base_price"]) for x in hits}

    # Uptown sells Mango at the Premium price; Mint isn't on the list so it keeps its own price.
    assert await prices(uptown["id"]) == {"Mango": ("22.99", "19.99"), "Mint": ("19.99", "19.99")}
    assert await prices(main) == {"Mango": ("19.99", "19.99"), "Mint": ("19.99", "19.99")}
    ids = [v["variant_id"] for v in (await client.get(f"{API}/variants?search=geek", headers=h)).json()]
    at = await client.get(f"{API}/variants/prices", params={"ids": ids, "branch_id": uptown["id"]}, headers=h)
    assert sorted(at.json().values()) == ["19.99", "22.99"]
    # Another shop's location can't be used to read prices.
    theirs_branch = (await client.get(f"{API}/branches", headers=bearer(other))).json()[0]["id"]
    at = await client.get(
        f"{API}/variants/prices", params={"ids": ids, "branch_id": theirs_branch}, headers=h
    )
    assert sorted(at.json().values()) == ["19.99", "19.99"]

    # A switched-off list isn't used.
    await client.patch(
        f"{API}/price-lists/{premium['id']}", json={"name": "Premium", "is_active": False}, headers=h
    )
    assert (await prices(uptown["id"]))["Mango"] == ("19.99", "19.99")

    # Deleting the list sends the location back to normal prices.
    assert (await client.delete(f"{API}/price-lists/{premium['id']}", headers=h)).status_code == 200
    branches = {b["name"]: b for b in (await client.get(f"{API}/branches", headers=h)).json()}
    assert branches["Uptown"]["price_list_id"] is None
    # Clearing it again is fine.
    cleared = await client.patch(f"{API}/branches/{main}", json={"price_list_id": None}, headers=h)
    assert cleared.status_code == 200


async def test_bulk_price(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    cigars = await _post(client, owner, "categories", {"name": "Cigars"})

    async def add(name: str, prices: list[str], **more: Any) -> str:
        options = {"option_names": ["Size"]} if len(prices) > 1 else {}
        variants = [
            {"price": p, **({"option_values": [f"S{i}"]} if options else {})} for i, p in enumerate(prices)
        ]
        made = await _post(client, owner, "products", {"name": name, "variants": variants, **options, **more})
        return str(made["id"])

    async def bulk(code: int = 200, **body: Any) -> Any:
        done = await client.post(f"{API}/products/bulk", json=body, headers=h)
        assert done.status_code == code, done.text
        return done.json()

    async def listed(status: str) -> dict[str, tuple[Decimal, Decimal]]:
        rows = (await client.get(f"{API}/products", params={"status": status}, headers=h)).json()["items"]
        return {r["name"]: (Decimal(r["price_min"]), Decimal(r["price_max"])) for r in rows}

    hidden = {"category_id": cigars["id"], "is_active": False}
    robusto = await add("Robusto", ["0", "0"], **hidden)
    await add("Toro", ["0", "7.50"], **hidden)
    await add("Old one", ["5"], **hidden)
    lighter = await add("Lighter", ["3"])

    # A product with a $0 variant is not put back on sale.
    back = await bulk(ids=[robusto], action="activate")
    assert back == {"changed": 0, "unpriced": 1, "only_location": 0}

    # Every archived cigar: only the $0 variants get the price, and only those products go on sale.
    match = {"status": "archived", "category_id": cigars["id"]}
    done = await bulk(match=match, action="set_price", price="9.99", only_unpriced=True, activate=True)
    assert done == {"changed": 2, "unpriced": 0, "only_location": 0}
    price = Decimal("9.99")
    assert await listed("active") == {
        "Lighter": (Decimal(3), Decimal(3)),
        "Robusto": (price, price),
        "Toro": (Decimal("7.50"), price),
    }
    assert list(await listed("archived")) == ["Old one"]

    # Without that switch every variant changes; the rest of the shop doesn't.
    assert (await bulk(ids=[robusto, lighter], action="set_price", price="4"))["changed"] == 2
    assert (await listed("active"))["Robusto"] == (Decimal(4), Decimal(4))
    assert (await listed("active"))["Toro"] == (Decimal("7.50"), price)

    # No price, a $0 price, nothing picked, and deleting a whole list are refused.
    await bulk(422, ids=[lighter], action="set_price")
    await bulk(422, ids=[lighter], action="set_price", price="0")
    await bulk(422, action="archive")
    await bulk(422, match=match, action="delete")

    # Another shop's products are out of reach, and a cashier can't set prices.
    cashier = await add_user(client, owner, Role.Cashier)
    body = {"ids": [lighter], "action": "set_price", "price": "1"}
    assert (await client.post(f"{API}/products/bulk", json=body, headers=bearer(cashier))).status_code == 403
    other = await register(client, username="other", email="other@example.com", phone="(202) 555-0188")
    outside = await client.post(f"{API}/products/bulk", json=body, headers=bearer(other))
    assert outside.json() == {"changed": 0, "unpriced": 0, "only_location": 0}
    assert (await listed("active"))["Lighter"] == (Decimal(4), Decimal(4))


async def test_bulk_locations(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    main = await _branch(client, owner)
    uptown = (await _post(client, owner, "branches", {"name": "Uptown"}))["id"]
    harbor = (await _post(client, owner, "branches", {"name": "Harbor"}))["id"]

    async def add(name: str, **more: Any) -> str:
        body = {"name": name, "variants": [{"price": "5", "cost": "2"}], **more}
        return str((await _post(client, owner, "products", body))["id"])

    async def bulk(action: str, value: str | None, ids: list[str], code: int = 200) -> Any:
        body = {"ids": ids, "action": action, "value": value}
        done = await client.post(f"{API}/products/bulk", json=body, headers=h)
        assert done.status_code == code, done.text
        return done.json()

    async def sold_at() -> dict[str, Any]:
        rows = (await client.get(f"{API}/products", headers=h)).json()["items"]
        return {r["name"]: "all" if r["all_locations"] else set(r["branch_ids"]) for r in rows}

    everywhere = await add("Everywhere")
    single = await add("Single", all_locations=False, branch_ids=[main])
    both = [everywhere, single]

    # Off at one location: the others stay. A product's only location is kept.
    assert await bulk("remove_location", main, both) == {"changed": 1, "unpriced": 0, "only_location": 1}
    assert await sold_at() == {"Everywhere": {uptown, harbor}, "Single": {main}}
    # Again changes nothing more.
    assert (await bulk("remove_location", main, [everywhere]))["changed"] == 0

    assert (await bulk("add_location", uptown, both))["changed"] == 1
    assert await sold_at() == {"Everywhere": {uptown, harbor}, "Single": {main, uptown}}
    assert (await bulk("remove_location", main, [single]))["changed"] == 1
    assert (await sold_at())["Single"] == {uptown}

    # A closed location doesn't count as the one that is left.
    closed = await client.patch(f"{API}/branches/{harbor}", json={"is_active": False}, headers=h)
    assert closed.status_code == 200, closed.text
    assert (await bulk("remove_location", uptown, [everywhere]))["only_location"] == 1

    # A location must be given, and be this shop's.
    await bulk("add_location", None, [single], 422)
    other = await register(client, username="other", email="other@example.com", phone="(202) 555-0188")
    await bulk("add_location", await _branch(client, other), [single], 404)

    # Costs in the list are for people who can edit products.
    cashier = await add_user(client, owner, Role.Cashier)
    for who, cost in ((owner, Decimal(2)), (cashier, None)):
        row = (await client.get(f"{API}/products", headers=bearer(who))).json()["items"][0]
        assert (row["cost_min"] and Decimal(row["cost_min"])) == cost


async def test_history_of_one_product(client: AsyncClient) -> None:
    owner = await register(client)
    main = await _branch(client, owner)
    ids = []
    for name in ("Mango", "Mint"):
        body = {"name": name, "variants": [{"price": "5", "stock": {main: "3"}}]}
        ids.append((await _post(client, owner, "products", body))["id"])
    history = await client.get(
        f"{API}/inventory/history", params={"product_id": ids[0]}, headers=bearer(owner)
    )
    assert [r["product_name"] for r in history.json()["items"]] == ["Mango"]


async def test_each_in_a_file_is_the_piece_unit(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    names = ("Each", "ea", "Piece", "PCS", "")
    csv = "Item name,Price,Unit\n" + "".join(f"Item {i},5,{name}\n" for i, name in enumerate(names))
    done = await client.post(f"{API}/products/import", json={"csv": csv}, headers=h)
    assert done.json()["created"] == 5, done.text
    units = (await client.get(f"{API}/units", headers=h)).json()
    assert [(u["name"], u["products"]) for u in units][0] == ("Piece", 4) and len(units) == 4


async def test_barcodes_for_items_without_one(client: AsyncClient) -> None:
    owner = await register(client)
    variants = [
        {"option_values": ["Mint"], "price": "5"},
        {"option_values": ["Mango"], "price": "5", "barcode": "0123"},
    ]
    made = await _post(
        client, owner, "products", {"name": "A", "option_names": ["Flavor"], "variants": variants}
    )
    ids = {v["name"]: v["id"] for v in made["variants"]}
    body = {"ids": list(ids.values())}
    codes = (await client.post(f"{API}/variants/barcodes", json=body, headers=bearer(owner))).json()
    assert set(codes) == {ids["Mint"]}
    code = codes[ids["Mint"]]
    assert len(code) == 13 and code[0] == "2"
    assert sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(code)) % 10 == 0
    after = (await client.get(f"{API}/products/{made['id']}", headers=bearer(owner))).json()
    assert {v["name"]: v["barcode"] for v in after["variants"]} == {"Mint": code, "Mango": "0123"}
    # Again changes nothing; another shop's items and a cashier can't.
    again = await client.post(f"{API}/variants/barcodes", json=body, headers=bearer(owner))
    assert again.json() == {}
    other = await register(client, username="other", email="other@example.com", phone="(202) 555-0188")
    assert (await client.post(f"{API}/variants/barcodes", json=body, headers=bearer(other))).json() == {}
    cashier = await add_user(client, owner, Role.Cashier)
    no = await client.post(f"{API}/variants/barcodes", json=body, headers=bearer(cashier))
    assert no.status_code == 403


async def test_fill_a_price_list(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    cigars = await _post(client, owner, "categories", {"name": "Cigars"})
    box = await _post(client, owner, "categories", {"name": "Boxes", "parent_id": cigars["id"]})
    ids = {}
    for name, price, extra in (
        ("Papers", "2.49", {}),
        ("Box", "100", {"category_id": box["id"]}),
        ("Free", "0", {}),
        ("Typed", "9", {"price_type": "variable"}),
    ):
        body = {"name": name, "variants": [{"price": price}], **extra}
        ids[name] = (await _post(client, owner, "products", body))["id"]
    listed = await _post(client, owner, "price-lists", {"name": "Wholesale"})

    async def fill(code: int = 200, **body: Any) -> Any:
        done = await client.post(f"{API}/price-lists/{listed['id']}/fill", json=body, headers=h)
        assert done.status_code == code, done.text
        return done.json()

    async def price(name: str) -> str | None:
        product = (await client.get(f"{API}/products/{ids[name]}", headers=h)).json()
        found: str | None = product["variants"][0]["prices"].get(listed["id"])
        return found

    assert await fill(percent="-15") == {"variants": 2}
    assert [await price(n) for n in ids] == ["2.12", "85.00", None, None]
    # One category, with what is under it; then only what is missing.
    assert await fill(percent="-50", category_id=cigars["id"]) == {"variants": 1}
    assert [await price("Papers"), await price("Box")] == ["2.12", "50.00"]
    ids["New"] = (await _post(client, owner, "products", {"name": "New", "variants": [{"price": "10"}]}))[
        "id"
    ]
    assert await fill(percent="0", only_missing=True) == {"variants": 1}
    assert [await price("New"), await price("Box")] == ["10.00", "50.00"]
    await fill(422, percent="-100")
    await fill(404, percent="0", category_id=listed["id"])


async def test_type_prices_in_a_group(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    cigars = await _post(client, owner, "categories", {"name": "Cigars"})
    vape = {
        "name": "Geek Bar",
        "option_names": ["Flavor"],
        "variants": [
            {"option_values": ["Mint"], "price": "20", "sku": "GB-M"},
            {"option_values": ["Mango"], "price": "21"},
        ],
    }
    made = await _post(client, owner, "products", vape)
    mint, mango = (v["id"] for v in made["variants"])
    box = {"name": "Box", "category_id": cigars["id"], "variants": [{"price": "100"}]}
    await _post(client, owner, "products", box)
    typed = {"name": "Typed", "price_type": "variable", "variants": [{"price": "0"}]}
    await _post(client, owner, "products", typed)
    group = await _post(client, owner, "price-lists", {"name": "DHA"})
    url = f"{API}/price-lists/{group['id']}/prices"

    async def rows(**params: Any) -> list[tuple[str, str, str | None]]:
        page = (await client.get(url, params=params, headers=h)).json()
        assert page["total"] >= len(page["items"])
        return [(r["product_name"], r["variant_name"], r["price"]) for r in page["items"]]

    async def put(prices: dict[str, str | None], code: int = 200) -> None:
        body = {"prices": [{"variant_id": v, "price": p} for v, p in prices.items()]}
        done = await client.put(url, json=body, headers=h)
        assert done.status_code == code, done.text

    everything = [("Box", "", None), ("Geek Bar", "Mint", None), ("Geek Bar", "Mango", None)]
    assert await rows() == everything
    await put({mint: "25", mango: "26.5"})
    assert await rows(show="set") == [("Geek Bar", "Mint", "25.00"), ("Geek Bar", "Mango", "26.50")]
    assert await rows(show="missing") == [("Box", "", None)]
    await put({mint: None, mango: "27"})
    assert await rows(search="geek mango") == [("Geek Bar", "Mango", "27.00")]
    assert await rows(search="gb-m") == [("Geek Bar", "Mint", None)]
    assert await rows(category_id=cigars["id"]) == [("Box", "", None)]
    assert await rows(page=2, page_size=2) == [("Geek Bar", "Mango", "27.00")]
    await put({mint: "0"}, 422)
    await put({group["id"]: "5"}, 404)

    other = bearer(await register(client, username="other", email="o@example.com", phone="(202) 555-0188"))
    assert (await client.get(url, headers=other)).status_code == 404
    cashier = bearer(await add_user(client, owner, Role.Cashier))
    body = {"prices": [{"variant_id": mint, "price": "1"}]}
    assert (await client.put(url, json=body, headers=cashier)).status_code == 403
