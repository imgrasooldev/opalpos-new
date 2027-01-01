"""The product library: admins fill it from a file, a shop copies what it sells."""

from httpx import AsyncClient

from tests.test_admin import admin_headers
from tests.test_admin_setup import API, _body
from tests.test_registers import _call

LIB = "/api/v1/admin/library"
FILE = (
    "Item name,Option 1 name,Option 1 value,SKU,Barcode,Price,Category,Brand,E-liquid ml,Age restricted\n"
    "Cloud Bar,Flavor,Mango,CB-1,850000000011,19.99,Disposables,Cloud,16,yes\n"
    "Cloud Bar,Flavor,Mint,CB-2,850000000028,19.99,Disposables,Cloud,16,yes\n"
    "Torch lighter,,,TL-1,850000000035,,Lighters,Flame,,no\n"
)


async def _shop(client: AsyncClient, headers: dict[str, str]) -> dict[str, str]:
    await client.post(API, json=_body(), headers=headers)
    login = {"login": _body()["username"], "password": _body()["password"]}
    return (await client.post("/api/v1/auth/login", json=login)).json()


async def test_admin_fills_library_and_shop_adds_products(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    owner = await _shop(client, headers)
    done = (await client.post(f"{LIB}/import", json={"csv": FILE}, headers=headers)).json()
    assert done == {"created": 2, "updated": 0, "errors": []}

    # The same file with one new flavor and a new price: updates, and Mint stays.
    more = FILE.splitlines()[0] + "\nCloud Bar,Flavor,Mango,CB-1,850000000011,21.99,,,16,\n"
    more += "Cloud Bar,Flavor,Grape,CB-3,850000000042,19.99,,,16,\n"
    done = (await client.post(f"{LIB}/import", json={"csv": more}, headers=headers)).json()
    assert done == {"created": 0, "updated": 1, "errors": []}

    page = await _call(client, "GET", owner, "library")
    bar, torch = page["items"]
    assert (bar["variants"], bar["price_min"], bar["price_max"]) == (3, "19.99", "21.99")
    assert bar["category"] == "Disposables" and not bar["added"]
    scanned = await _call(client, "GET", owner, "library?q=850000000028")
    assert [r["name"] for r in scanned["items"]] == ["Cloud Bar"]
    facets = await _call(client, "GET", owner, "library/filters")
    assert facets == {"categories": ["Disposables", "Lighters"], "brands": ["Cloud", "Flame"], "total": 2}

    # No suggested price: the shop has to type one.
    picks = {"items": [{"id": bar["id"]}, {"id": torch["id"]}]}
    first = await _call(client, "POST", owner, "library/add", picks)
    assert first == {"added": 1, "errors": ["Torch lighter: type a price first"]}
    picks = {"items": [{"id": bar["id"]}, {"id": torch["id"], "price": "9.50"}]}
    second = await _call(client, "POST", owner, "library/add", picks)
    assert second == {"added": 1, "errors": ["Cloud Bar: already in your shop"]}

    mine = (await _call(client, "GET", owner, "products"))["items"]
    assert [(p["name"], p["variants"], p["category"], p["brand"]) for p in mine] == [
        ("Cloud Bar", 3, "Disposables", "Cloud"),
        ("Torch lighter", 1, "Lighters", "Flame"),
    ]
    assert mine[1]["price_min"] == "9.50" and mine[1]["age_restricted"] is False
    assert (await _call(client, "GET", owner, "library?hide_added=true"))["total"] == 0
    listed = (await client.get(LIB, headers=headers)).json()["items"]
    assert [r["shops"] for r in listed] == [1, 1]

    # Deleting from the library leaves the shop's copy.
    gone = await client.post(f"{LIB}/delete", json={"ids": [bar["id"]]}, headers=headers)
    assert gone.status_code == 200
    assert (await _call(client, "GET", owner, "products"))["total"] == 2


async def test_library_edit_hide_and_duplicate_barcode(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    owner = await _shop(client, headers)
    body = {"name": "Rolling papers", "variants": [{"barcode": "716165000013", "price": "2.49"}]}
    made = await client.post(LIB, json=body, headers=headers)
    assert made.status_code == 201, made.text
    clash = await client.post(LIB, json={**body, "name": "Other papers"}, headers=headers)
    assert clash.status_code == 409 and clash.json()["error"]["code"] == "barcode_taken"

    url = f"{LIB}/{made.json()['id']}"
    hidden = await client.put(url, json={**body, "is_active": False}, headers=headers)
    assert hidden.json()["variants"][0]["id"] == made.json()["variants"][0]["id"]
    assert (await _call(client, "GET", owner, "library"))["total"] == 0
    assert (await client.get(LIB, headers=headers)).json()["total"] == 1
    # Shops can't reach the admin side.
    shop = {"Authorization": f"Bearer {owner['access_token']}"}
    assert (await client.get(LIB, headers=shop)).status_code == 401


async def test_big_import_is_quick_repeatable_and_names_bad_rows(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    top = "Item name,Option 1 name,Option 1 value,Barcode,Category\n"
    rows = [f"Juice {i},Flavor,{flavor},,E-Liquids" for i in range(1200) for flavor in ("Mango", "Mint")]
    rows.insert(0, "First,,,850000000011,Lighters")
    rows += ["Second,,,850000000011,Lighters", ",,,,", "Third,Flavor,,,", "Fourth,,,850000000011,Lighters"]
    big = top + "\n".join(rows) + "\n"
    done = (await client.post(f"{LIB}/import", json={"csv": big}, headers=headers)).json()
    assert (done["created"], done["updated"]) == (1201, 0)
    taken = "Barcode 850000000011 is already on another library product."
    assert done["errors"][:2] == [f"Row 2403: {taken}", "Row 2404: Item name is empty"]
    assert done["errors"][3] == f"Row 2406: {taken}" and len(done["errors"]) == 4

    # Sent again: nothing is doubled, and a barcode already in the library is still refused.
    again = (await client.post(f"{LIB}/import", json={"csv": big}, headers=headers)).json()
    assert (again["created"], again["updated"]) == (0, 1201)
    assert again["errors"] == done["errors"]
    page = (await client.get(f"{LIB}?q=Juice 7&page_size=1", headers=headers)).json()
    assert page["items"][0]["variants"] == 2 and page["items"][0]["detail"] == "Mango, Mint"
    assert (await client.get(f"{LIB}/filters", headers=headers)).json()["total"] == 1201

    many = top + "x,,,,\n" * 20_001
    refused = await client.post(f"{LIB}/import", json={"csv": many}, headers=headers)
    assert refused.status_code == 422 and "20,000" in refused.text
