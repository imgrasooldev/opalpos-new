"""Shop dashboard: trends from one day to another, only the parts a person may see, and their own layout."""

from datetime import date, timedelta

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_auth import register
from tests.test_business import add_user, bearer

API = "/api/v1"


async def test_shop_dashboard_trends(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    branch = (await client.get(f"{API}/branches", headers=h)).json()[0]["id"]
    await client.post(f"{API}/customers", json={"first_name": "Ana", "phone": "2125550199"}, headers=h)
    product = (
        await client.post(
            f"{API}/products",
            json={"name": "Mint pod", "age_restricted": False, "variants": [{"price": "9.99"}]},
            headers=h,
        )
    ).json()
    variant = product["variants"][0]["id"]
    for reason, qty in (("received", "12"), ("damaged", "2")):
        response = await client.post(
            f"{API}/inventory/adjust",
            json={"branch_id": branch, "reason": reason, "lines": [{"variant_id": variant, "quantity": qty}]},
            headers=h,
        )
        assert response.status_code == 200, response.text

    body = (await client.get(f"{API}/dashboard", headers=h)).json()
    assert body["unit"] == "day" and len(body["points"]) == 30
    assert body["current"]["new_customers"] == 1
    assert float(body["current"]["units_received"]) == 12
    assert float(body["current"]["units_lost"]) == 2
    assert body["current"]["hours_worked"] == 0
    assert body["points"][-1]["new_customers"] == 1

    end = date.fromisoformat(body["end"])
    year = (
        await client.get(
            f"{API}/dashboard", params={"from": str(end - timedelta(days=364)), "to": str(end)}, headers=h
        )
    ).json()
    assert year["unit"] == "month" and year["current"]["new_customers"] == 1
    old = (
        await client.get(f"{API}/dashboard", params={"from": "2020-01-01", "to": "2020-01-31"}, headers=h)
    ).json()
    assert old["current"]["new_customers"] == 0

    # A cashier sees only what their role allows: no time cards or drawer totals.
    cashier = await add_user(client, owner, role=Role.Cashier)
    seen = (await client.get(f"{API}/dashboard", headers=bearer(cashier))).json()
    assert seen["current"]["hours_worked"] is None and seen["current"]["drawer_difference"] is None
    assert seen["current"]["new_customers"] == 1


async def test_shop_user_saves_own_layout(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    url = f"{API}/dashboard/layout"
    assert (await client.get(url, headers=h)).json() == {"widgets": None}
    layout = {"widgets": [{"id": "stock", "size": "half", "hidden": False}]}
    assert (await client.put(url, json=layout, headers=h)).status_code == 200
    assert (await client.get(url, headers=h)).json() == layout
