"""What a register keeps on the device to sell without the internet."""

from datetime import UTC, datetime
from typing import Any

from httpx import AsyncClient
from sqlalchemy import update

from app.core.database import SessionLocal
from app.modules.catalog.models import Product
from tests.test_auth import register
from tests.test_registers import _call
from tests.test_stock_ops import _shop
from tests.test_team import add, bearer, me, roles_by_name

URL = "/api/v1/register/offline"


async def _device(client: AsyncClient, owner: dict[str, str], branch_id: str, name: str = "Front") -> str:
    made = await _call(client, "POST", owner, "registers", {"name": name, "branch_id": branch_id}, 201)
    done = await client.post("/api/v1/registers/activate", json={"code": made["pair_code"]})
    token: str = done.json()["device_token"]
    return token


async def _get(client: AsyncClient, device: str, version: str = "") -> dict[str, Any]:
    r = await client.get(
        URL, params={"version": version} if version else {}, headers={"X-Register-Token": device}
    )
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


async def _items(client: AsyncClient, device: str, ids: list[str]) -> dict[str, dict[str, Any]]:
    r = await client.post(f"{URL}/items", json={"ids": ids}, headers={"X-Register-Token": device})
    assert r.status_code == 200, r.text
    return {item["name"]: item for item in r.json()["items"]}


async def test_everything_needed_to_price_a_cart(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, uptown, product = s["owner"], s["main"], s["uptown"], s["product"]
    await _call(client, "POST", owner, "taxes", {"name": "NY sales tax", "rate": "8.875"}, 201)
    there = {"name": "Uptown tax", "rate": "1", "all_locations": False, "branch_ids": [uptown["id"]]}
    await _call(client, "POST", owner, "taxes", there, 201)
    vapes = await _call(client, "POST", owner, "categories", {"name": "Vapes"}, 201)
    pods = await _call(client, "POST", owner, "categories", {"name": "Pods", "parent_id": vapes["id"]}, 201)
    offer = {"name": "10% off", "kind": "percent", "value": "10", "applies_to": "categories"}
    # Not started yet: the device needs it too, it may be offline when it starts.
    offer |= {"target_ids": [vapes["id"]], "starts_on": "2099-01-01"}
    await _call(client, "POST", owner, "offers", offer, 201)
    roles = await roles_by_name(client, owner)
    cashier = roles["Cashier"]["id"]
    await add(client, owner, username="sam", name="Sam", role_id=cashier, pin="1111", branch_ids=[main["id"]])
    await add(
        client, owner, username="kim", name="Kim", role_id=cashier, pin="2222", branch_ids=[uptown["id"]]
    )
    device = await _device(client, owner, main["id"])

    # No log-in: the device alone.
    got = await _get(client, device)
    data = got["data"]
    assert data["register_name"] == "Front" and data["branch_id"] == main["id"]
    assert [(t["name"], t["rate"]) for t in data["taxes"]] == [("NY sales tax", "8.8750")]
    assert set(data["offers"][0]["covers"]) == {vapes["id"], pods["id"]}
    assert data["offers"][0]["starts_on"] == "2099-01-01"
    assert data["age_check"]["minimum_age"] == 21 and data["receipt"]["location"] == main["name"]
    # Sam works here, Kim doesn't; the owner has no PIN yet.
    assert [p["name"] for p in data["people"]] == ["Sam"] and "sales.sell" in data["people"][0]["permissions"]
    my_id = (await me(client, owner))["id"]
    await client.patch(f"/api/v1/team/users/{my_id}", json={"pin": "7777"}, headers=bearer(owner))
    people = {p["id"]: p["permissions"] for p in (await _get(client, device))["data"]["people"]}
    assert "approvals.give" in people[my_id] and "settings.edit" not in people[my_id]

    items = await _items(client, device, [i["id"] for i in data["items"]])
    item = items[product["name"]]
    assert item["version"] == next(i["version"] for i in data["items"] if i["id"] == item["id"])
    assert {v["name"]: v["price"] for v in item["variants"]} == {"Mango": "20.00", "Mint": "20.00"}
    assert item["tax_ids"] is None and item["age_restricted"] and not item["allow_decimal"]
    assert "cost" not in str(items) and "pin" not in str(data["people"])


async def test_only_changes_are_downloaded_again(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, uptown, product = s["owner"], s["main"], s["uptown"], s["product"]
    prices = await _call(client, "POST", owner, "price-lists", {"name": "Uptown prices"}, 201)
    two_prices = {"name": "Lighter", "variants": [{"price": "2.00", "prices": {prices["id"]: "2.50"}}]}
    lighter = await _call(client, "POST", owner, "products", two_prices, 201)
    front = await _device(client, owner, main["id"])
    other = await _device(client, owner, uptown["id"], "Uptown 1")

    async def versions(device: str) -> dict[str, str]:
        return {i["id"]: i["version"] for i in (await _get(client, device))["data"]["items"]}

    first = await _get(client, front)
    same = await _get(client, front, first["version"])
    assert same["data"] is None and same["version"] == first["version"]
    before, before_uptown = await versions(front), await versions(other)
    assert set(before) == {product["id"], lighter["id"]}

    # Uptown gets its own price list: the item changes there, not here.
    await _call(client, "PATCH", owner, f"branches/{uptown['id']}", {"price_list_id": prices["id"]})
    assert await versions(front) == before
    after = await versions(other)
    assert {i for i in after if after[i] != before_uptown[i]} == {lighter["id"]}
    for device, price in ((front, "2.00"), (other, "2.50")):
        asked = await _items(client, device, [lighter["id"]])
        assert asked["Lighter"]["variants"][0]["price"] == price

    # One new price at the item itself: only that item is fetched again.
    whole = await _call(client, "GET", owner, f"products/{lighter['id']}")
    fields = {"name": "Lighter", "variants": [{"id": whole["variants"][0]["id"], "price": "3.00"}]}
    await _call(client, "PUT", owner, f"products/{lighter['id']}", fields)
    now = await versions(front)
    assert {i for i in now if now[i] != before[i]} == {lighter["id"]}

    # Also when only the end of a very long name changes.
    seen = []
    for end in "ab":
        fields["name"] = "Lighter " + "x" * 190 + end
        await _call(client, "PUT", owner, f"products/{lighter['id']}", fields)
        async with SessionLocal() as session:  # the time of the change alone must not be what shows it
            await session.execute(update(Product).values(updated_at=datetime(2026, 1, 1, tzinfo=UTC)))
            await session.commit()
        seen.append((await versions(front))[lighter["id"]])
    assert seen[0] != seen[1]

    # Deleted: not in the list, and not given when asked for.
    await _call(client, "DELETE", owner, f"products/{lighter['id']}", code=204)
    changed = await _get(client, front, first["version"])
    assert [i["id"] for i in changed["data"]["items"]] == [product["id"]]
    assert await _items(client, front, [lighter["id"]]) == {}


async def test_only_a_register_gets_it(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main = s["owner"], s["main"]
    assert (await client.get(URL)).status_code == 409
    made = await _call(client, "POST", owner, "registers", {"name": "Front", "branch_id": main["id"]}, 201)
    device = (await client.post("/api/v1/registers/activate", json={"code": made["pair_code"]})).json()[
        "device_token"
    ]
    here = {"X-Register-Token": device}
    assert (await client.get(URL, headers=here)).status_code == 200

    # Another shop's items are never given.
    other = await register(
        client, username="other", business_name="Other Shop", email="other@example.com", phone="2025550199"
    )
    theirs = await _call(
        client, "POST", other, "products", {"name": "Secret", "variants": [{"price": "2.00"}]}, 201
    )
    assert await _items(client, device, [theirs["id"]]) == {}
    too_many = await client.post(f"{URL}/items", json={"ids": [theirs["id"]] * 201}, headers=here)
    assert too_many.status_code == 422

    # Unpaired (lost or stolen): nothing more.
    await _call(client, "POST", owner, f"registers/{made['id']}/unpair")
    assert (await client.get(URL, headers=here)).status_code == 409
    asked = await client.post(f"{URL}/items", json={"ids": [theirs["id"]]}, headers=here)
    assert asked.status_code == 409
