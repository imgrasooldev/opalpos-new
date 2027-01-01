"""OpalPOS sets a shop up for its owner: stores, registers, printed pairing codes, and how far each store is."""

from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient

from tests.test_admin import admin_headers
from tests.test_registers import _call

API = "/api/v1/admin/businesses"


def _body(**extra: Any) -> dict[str, Any]:
    return {
        "business_name": "Ghulam Smoke Store",
        "owner_name": "Gee Owner",
        "username": "ghulam",
        "password": "first-pass-123",
        **extra,
    }


STORES = [
    {
        "name": f"Store {n}",
        "address": f"{n}00 Main St",
        "city": "Dallas",
        "state": "TX",
        "postal_code": "75201",
        "registers": 3,
    }
    for n in (1, 2, 3)
]


async def test_set_up_three_stores_with_nine_registers(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    made = await client.post(API, json=_body(stores=STORES), headers=headers)
    assert made.status_code == 201, made.text
    assert made.json()["branches_count"] == 3  # no "Main branch" left over
    url = f"{API}/{made.json()['id']}/setup"

    shop = (await client.get(url, headers=headers)).json()
    assert [s["name"] for s in shop["stores"]] == ["Store 1", "Store 2", "Store 3"]
    assert all(s["stage"] == "setup" and len(s["registers"]) == 3 for s in shop["stores"])
    assert shop["stores"][1]["registers"][2]["name"] == "Store 2 · Counter 3"
    assert shop["stores"][0]["address"] == "100 Main St, Dallas, TX 75201"
    first = shop["stores"][0]["id"]

    # Nine codes, good for two weeks. Printing again voids the old ones.
    old = (await client.post(f"{url}/codes", json={}, headers=headers)).json()
    assert len({c["code"] for c in old["codes"]}) == 9
    left = datetime.fromisoformat(old["expires_at"]).replace(tzinfo=UTC) - datetime.now(UTC)
    assert timedelta(days=6) < left <= timedelta(days=7)
    sheet = (await client.post(f"{url}/codes", json={"branch_id": first}, headers=headers)).json()
    assert [c["store"] for c in sheet["codes"]] == ["Store 1"] * 3

    sent = await client.put(f"{url}/stores/{first}/shipped", json={"shipped": True}, headers=headers)
    assert sent.json()["stores"][0]["stage"] == "shipped" and sent.json()["stores"][0]["shipped_at"]

    login = await client.post("/api/v1/auth/login", json={"login": "ghulam", "password": "first-pass-123"})
    owner = login.json()
    await _call(client, "POST", owner, "registers/pair", {"code": old["codes"][0]["code"]}, 400)
    device = ""
    for code in sheet["codes"]:
        device = (await _call(client, "POST", owner, "registers/pair", {"code": code["code"]}))[
            "device_token"
        ]
    # Another store's code from the first sheet still works.
    await _call(client, "POST", owner, "registers/pair", {"code": old["codes"][3]["code"]})
    shop = (await client.get(url, headers=headers)).json()
    assert [(s["stage"], s["paired"]) for s in shop["stores"]] == [("paired", 3), ("setup", 1), ("setup", 0)]
    done = await client.post(f"{url}/codes", json={"branch_id": first}, headers=headers)
    assert done.status_code == 409

    # The first sale makes the store live.
    product = await _call(
        client,
        "POST",
        owner,
        "products",
        {"name": "Lighter", "age_restricted": False, "variants": [{"price": "2.00"}]},
        201,
    )
    sale = {
        "lines": [{"variant_id": product["variants"][0]["id"], "quantity": "1"}],
        "payments": [{"method": "card", "amount": "2.00"}],
    }
    await _call(client, "POST", owner, "register/sales", sale, 201, device)
    shop = (await client.get(url, headers=headers)).json()
    assert [s["stage"] for s in shop["stores"]] == ["live", "setup", "setup"]


async def test_add_stores_and_registers_later(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    twice = await client.post(API, json=_body(stores=[STORES[0], STORES[0]]), headers=headers)
    assert twice.status_code == 422
    made = await client.post(API, json=_body(), headers=headers)
    url = f"{API}/{made.json()['id']}/setup"
    main = (await client.get(url, headers=headers)).json()["stores"][0]
    assert main["name"] == "Main branch" and main["registers"] == [] and main["stage"] == "setup"

    for count in (1, 2):
        added = await client.post(
            f"{url}/stores/{main['id']}/registers", json={"count": count}, headers=headers
        )
        assert added.status_code == 201, added.text
    names = [r["name"] for r in added.json()["stores"][0]["registers"]]
    assert names == [f"Main branch · Counter {n}" for n in (1, 2, 3)]

    more = await client.post(f"{url}/stores", json={**STORES[1], "registers": 1}, headers=headers)
    assert more.status_code == 201 and len(more.json()["stores"]) == 2
    again = await client.post(f"{url}/stores", json=STORES[1], headers=headers)
    assert again.status_code == 409
    # Another shop's store can't be reached from here.
    other = await client.post(API, json=_body(username="other", business_name="Other"), headers=headers)
    wrong = await client.post(
        f"{API}/{other.json()['id']}/setup/stores/{main['id']}/registers", json={"count": 1}, headers=headers
    )
    assert wrong.status_code == 404


async def test_setup_mode_keeps_what_the_admin_adds(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    made = await client.post(API, json=_body(stores=STORES[:2]), headers=headers)
    shop_id = made.json()["id"]
    opened = await client.post(f"{API}/{shop_id}/open-as-owner?setup_mode=true", headers=headers)
    assert opened.status_code == 200 and opened.json()["expires_in"] == 7200, opened.text
    admin = opened.json()
    me = await _call(client, "GET", admin, "auth/me")
    assert me["admin_view"]["setup"] is True

    csv = (
        "Item name,Option 1 name,Option 1 value,SKU,Price,Age restricted,Stock: Store 1,Stock: Store 2\n"
        "Geek Bar,Flavor,Mango,GB-M,19.99,yes,12,5\n"
        "Geek Bar,Flavor,Mint,GB-T,19.99,yes,8,3\n"
    )
    done = await _call(client, "POST", admin, "products/import", {"csv": csv})
    assert done["created"] == 1 and done["errors"] == []
    await _call(client, "POST", admin, "taxes", {"name": "Texas sales tax", "rate": "8.25"}, 201)
    left = (await client.get(f"{API}/{shop_id}/test-data", headers=headers)).json()
    assert left["rows"] == 0  # nothing waits to be removed

    # No sales or drawers while setting up; looking is fine.
    blocked = await client.post(
        "/api/v1/register/drawer/start",
        json={"opening_cash": "100"},
        headers={"Authorization": f"Bearer {admin['access_token']}"},
    )
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "setup_mode"

    # The plain "Open as owner" still adds test data only.
    plain = (await client.post(f"{API}/{shop_id}/open-as-owner", headers=headers)).json()
    assert (await _call(client, "GET", plain, "auth/me"))["admin_view"]["setup"] is False
    await _call(client, "POST", plain, "customers", {"first_name": "Try", "phone": "2125550111"}, 201)
    left = (await client.get(f"{API}/{shop_id}/test-data", headers=headers)).json()
    assert left["rows"] == 1


async def test_remove_registers(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    made = await client.post(API, json=_body(stores=[STORES[0]]), headers=headers)
    url = f"{API}/{made.json()['id']}/setup"
    login = await client.post("/api/v1/auth/login", json={"login": "ghulam", "password": "first-pass-123"})
    owner = login.json()
    codes = (await client.post(f"{url}/codes", json={}, headers=headers)).json()["codes"]
    one, two, three = (await client.get(url, headers=headers)).json()["stores"][0]["registers"]

    # Never used: gone for good, and its printed code with it.
    left = await client.delete(f"{url}/registers/{three['id']}", headers=headers)
    assert left.status_code == 200, left.text
    assert [r["id"] for r in left.json()["stores"][0]["registers"]] == [one["id"], two["id"]]
    await _call(client, "POST", owner, "registers/pair", {"code": codes[2]["code"]}, 400)
    assert {r["id"] for r in await _call(client, "GET", owner, "registers")} == {one["id"], two["id"]}

    # Used: not while its drawer is open; then its device is cut off and its history stays.
    device = (await _call(client, "POST", owner, "registers/pair", {"code": codes[0]["code"]}))[
        "device_token"
    ]
    await _call(client, "POST", owner, "register/drawer/start", {"opening_cash": "100"}, 200, device)
    busy = await client.delete(f"{url}/registers/{one['id']}", headers=headers)
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "drawer_open"
    await _call(client, "POST", owner, "register/drawer/end", {"counted_cash": "100"}, 200, device)
    left = await client.delete(f"{url}/registers/{one['id']}", headers=headers)
    assert [r["id"] for r in left.json()["stores"][0]["registers"]] == [two["id"]]
    mine = {r["id"]: r for r in await _call(client, "GET", owner, "registers")}
    assert mine[one["id"]]["is_active"] is False and mine[one["id"]]["paired"] is False
    again = await client.delete(f"{url}/registers/{one['id']}", headers=headers)
    assert again.status_code == 404

    # Another shop's register can't be reached from here.
    other = await client.post(API, json=_body(username="other", business_name="Other"), headers=headers)
    wrong = await client.delete(f"{API}/{other.json()['id']}/setup/registers/{two['id']}", headers=headers)
    assert wrong.status_code == 404


async def test_a_new_code_for_a_register_whose_app_was_removed(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    made = await client.post(API, json=_body(stores=[STORES[0]]), headers=headers)
    url = f"{API}/{made.json()['id']}/setup"
    login = await client.post("/api/v1/auth/login", json={"login": "ghulam", "password": "first-pass-123"})
    owner = login.json()
    code = (await client.post(f"{url}/codes", json={}, headers=headers)).json()["codes"][0]["code"]
    one = (await client.get(url, headers=headers)).json()["stores"][0]["registers"][0]
    old = (await _call(client, "POST", owner, "registers/pair", {"code": code}))["device_token"]
    await _call(client, "POST", owner, "register/drawer/start", {"opening_cash": "100"}, 200, old)

    sheet = await client.post(f"{url}/registers/{one['id']}/code", headers=headers)
    assert sheet.status_code == 200, sheet.text
    [row] = sheet.json()["codes"]
    assert row["register_name"] == one["name"]
    # The old device works until the code is used; then the same register goes on, its drawer still open.
    here = {"X-Register-Token": old}
    assert (await client.get("/api/v1/registers/device", headers=here)).status_code == 200
    new = await client.post("/api/v1/registers/activate", json={"code": row["code"]})
    assert new.status_code == 200, new.text
    assert (await client.get("/api/v1/registers/device", headers=here)).status_code == 409
    mine = {r["id"]: r for r in await _call(client, "GET", owner, "registers")}
    assert mine[one["id"]]["paired"] and mine[one["id"]]["drawer"]["opening_cash"] == "100.00"

    # Not for another shop's register, and not without an admin.
    other = await client.post(API, json=_body(username="other", business_name="Other"), headers=headers)
    wrong = await client.post(f"{API}/{other.json()['id']}/setup/registers/{one['id']}/code", headers=headers)
    assert wrong.status_code == 404
    assert (await client.post(f"{url}/registers/{one['id']}/code")).status_code == 401
