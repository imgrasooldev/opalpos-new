from httpx import AsyncClient

from app.core.database import SessionLocal
from app.modules.admin import service as admin_service
from tests.test_auth import REGISTER, register

ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "admin-pass-123"


async def admin_headers(client: AsyncClient) -> dict[str, str]:
    async with SessionLocal() as session:
        await admin_service.create_admin(session, "Platform Admin", ADMIN_EMAIL, ADMIN_PASSWORD)
    response = await client.post(
        "/api/v1/admin/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def add_second_business(client: AsyncClient) -> None:
    await register(
        client,
        business_name="Corner Shop",
        owner_name="Second Owner",
        username="second",
        email="second@example.com",
        phone="2025550110",
    )


async def test_admin_login_and_me(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    response = await client.get("/api/v1/admin/auth/me", headers=headers)
    assert response.json()["email"] == ADMIN_EMAIL


async def test_admin_login_wrong_password(client: AsyncClient) -> None:
    await admin_headers(client)
    response = await client.post("/api/v1/admin/auth/login", json={"email": ADMIN_EMAIL, "password": "nope"})
    assert response.status_code == 401


async def test_shop_token_cannot_open_admin_routes(client: AsyncClient) -> None:
    tokens = await register(client)
    response = await client.get(
        "/api/v1/admin/stats", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )
    assert response.status_code == 401


async def test_admin_token_cannot_open_shop_routes(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    response = await client.get("/api/v1/auth/me", headers=headers)
    assert response.status_code == 401


async def test_stats(client: AsyncClient) -> None:
    await register(client)
    await add_second_business(client)
    headers = await admin_headers(client)

    body = (await client.get("/api/v1/admin/stats", headers=headers)).json()
    assert body["businesses_total"] == 2
    assert body["businesses_active"] == 2
    assert body["users_total"] == 2
    assert body["new_businesses_7d"] == 2
    assert len(body["signups_last_14_days"]) == 14
    assert body["signups_last_14_days"][-1]["count"] == 2


async def test_list_and_search_businesses(client: AsyncClient) -> None:
    await register(client)
    await add_second_business(client)
    headers = await admin_headers(client)

    everything = (await client.get("/api/v1/admin/businesses", headers=headers)).json()
    assert everything["total"] == 2
    first = everything["items"][0]
    assert first["name"] == "Corner Shop"
    assert first["owner_username"] == "second"
    assert first["users_count"] == 1
    assert first["branches_count"] == 1

    by_owner = (await client.get("/api/v1/admin/businesses?search=owner.one", headers=headers)).json()
    assert [b["name"] for b in by_owner["items"]] == [REGISTER["business_name"]]


async def test_suspend_blocks_login_and_reactivate_allows_it(client: AsyncClient) -> None:
    tokens = await register(client)
    headers = await admin_headers(client)
    business_id = (await client.get("/api/v1/admin/businesses", headers=headers)).json()["items"][0]["id"]

    suspended = await client.patch(
        f"/api/v1/admin/businesses/{business_id}", json={"is_active": False}, headers=headers
    )
    assert suspended.json()["is_active"] is False

    login = {"login": "owner.one", "password": REGISTER["password"]}
    blocked = await client.post("/api/v1/auth/login", json=login)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "business_suspended"
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 403

    only_suspended = (await client.get("/api/v1/admin/businesses?status=suspended", headers=headers)).json()
    assert only_suspended["total"] == 1

    await client.patch(f"/api/v1/admin/businesses/{business_id}", json={"is_active": True}, headers=headers)
    assert (await client.post("/api/v1/auth/login", json=login)).status_code == 200


async def test_admin_adds_a_business_with_its_owner(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    body = {
        "business_name": "Puff Palace",
        "owner_name": "Dana Cruz",
        "username": "Puff.Palace",
        "email": "dana@example.com",
        "phone": "3055550190",
        "password": "first-pass-123",
        "timezone": "America/Chicago",
        "slug": "puffpalace",
    }
    created = await client.post("/api/v1/admin/businesses", json=body, headers=headers)
    assert created.status_code == 201, created.text
    row = created.json()
    assert (row["name"], row["slug"], row["owner_username"]) == ("Puff Palace", "puffpalace", "puff.palace")
    assert row["subscription_status"] == "trialing"
    assert row["branches_count"] == 1

    login = await client.post(
        "/api/v1/auth/login", json={"login": "puff.palace", "password": "first-pass-123"}
    )
    assert login.status_code == 200
    activity = await client.get(f"/api/v1/admin/businesses/{row['id']}/activity", headers=headers)
    assert activity.json()[0]["action"] == "created_business"

    again = await client.post("/api/v1/admin/businesses", json={**body, "slug": None}, headers=headers)
    assert again.status_code == 409  # same username
    taken = await client.post(
        "/api/v1/admin/businesses",
        json={**body, "username": "other.owner", "email": None, "phone": None, "slug": "puffpalace"},
        headers=headers,
    )
    assert taken.status_code == 409
    # Nothing half-made is left behind by the failed tries.
    page = (await client.get("/api/v1/admin/businesses", params={"search": "puff"}, headers=headers)).json()
    assert page["total"] == 1
