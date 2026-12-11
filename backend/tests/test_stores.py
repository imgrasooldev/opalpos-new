"""Store web addresses: made at sign-up, checked before HTTPS certificates, and used to log in."""

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from tests.test_admin import admin_headers
from tests.test_auth import REGISTER, register

STORES = "/api/v1/stores"


@pytest.fixture(autouse=True)
def store_domain(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "store_domain", "opalpossystems.com")


async def second_shop(client: AsyncClient, name: str, username: str, phone: str) -> dict[str, str]:
    return await register(
        client, business_name=name, username=username, email=f"{username}@example.com", phone=phone
    )


async def test_sign_up_makes_a_unique_store_address(client: AsyncClient) -> None:
    tokens = await register(client, business_name="Cloud Nine Smoke Shop")
    business = (
        await client.get("/api/v1/business", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    ).json()
    assert business["slug"] == "cloud-nine-smoke-shop"
    assert business["store_url"] == "https://cloud-nine-smoke-shop.opalpossystems.com"

    again = await second_shop(client, "Cloud Nine  Smoke Shop!", "second.owner", "2025550111")
    slug = (
        await client.get("/api/v1/business", headers={"Authorization": f"Bearer {again['access_token']}"})
    ).json()["slug"]
    assert slug == "cloud-nine-smoke-shop-2"

    reserved = await second_shop(client, "API", "third.owner", "2025550112")
    slug = (
        await client.get("/api/v1/business", headers={"Authorization": f"Bearer {reserved['access_token']}"})
    ).json()["slug"]
    assert slug == "api-store"


async def test_certificates_only_for_real_open_stores(client: AsyncClient) -> None:
    tokens = await register(client, business_name="Vapor Lane")
    me = (
        await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    ).json()

    async def check(domain: str) -> int:
        return (await client.get(f"{STORES}/tls-check", params={"domain": domain})).status_code

    assert await check("vapor-lane.opalpossystems.com") == 200
    assert await check("VAPOR-LANE.opalpossystems.com") == 200
    assert await check("nobody-here.opalpossystems.com") == 404
    assert await check("vapor-lane.example.com") == 404
    assert await check("api.opalpossystems.com") == 404
    assert await check("a.b.opalpossystems.com") == 404

    store = await client.get(f"{STORES}/vapor-lane")
    assert store.json() == {"slug": "vapor-lane", "name": "Vapor Lane"}
    assert (await client.get(f"{STORES}/nobody-here")).status_code == 404

    admin = await admin_headers(client)
    await client.patch(
        f"/api/v1/admin/businesses/{me['business_id']}", json={"is_active": False}, headers=admin
    )
    assert await check("vapor-lane.opalpossystems.com") == 404


async def test_store_login_only_for_its_own_accounts(client: AsyncClient) -> None:
    await register(client, business_name="Vapor Lane")
    await second_shop(client, "Desert Haze", "desert.owner", "2025550113")

    def login(store: str) -> dict[str, str]:
        return {"login": "owner.one", "password": "secret-pass-1", "store": store}

    assert (await client.post("/api/v1/auth/login", json=login("vapor-lane"))).status_code == 200
    other = await client.post("/api/v1/auth/login", json=login("desert-haze"))
    assert other.status_code == 401
    assert (await client.post("/api/v1/auth/login", json=login("no-such-store"))).status_code == 401


async def test_admin_changes_the_store_address(client: AsyncClient) -> None:
    tokens = await register(client, business_name="Blue Smoke Co.")
    me = (
        await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    ).json()
    await second_shop(client, "Puff Palace", "puff.owner", "2025550114")
    admin = await admin_headers(client)
    url = f"/api/v1/admin/businesses/{me['business_id']}"

    async def change(slug: str) -> int:
        return (await client.patch(url, json={"slug": slug}, headers=admin)).status_code

    assert await change("www") == 409
    assert await change("puff-palace") == 409
    assert await change("-bad-") == 422
    assert await change("Bad Name") == 422
    changed = await client.patch(url, json={"slug": "bluesmoke"}, headers=admin)
    assert changed.status_code == 200
    assert changed.json()["slug"] == "bluesmoke"
    assert changed.json()["store_url"] == "https://bluesmoke.opalpossystems.com"
    assert (await client.get(f"{STORES}/bluesmoke")).status_code == 200
    assert (await client.get(f"{STORES}/blue-smoke-co")).status_code == 404


async def test_sign_up_with_a_short_store_address(client: AsyncClient) -> None:
    tokens = await register(client, business_name="Cloud Nine Smoke Shop And Vape Lounge", slug="Cloud9")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    business = (await client.get("/api/v1/business", headers=headers)).json()
    assert business["slug"] == "cloud9"

    taken = await client.post(
        "/api/v1/auth/register",
        json={
            **REGISTER,
            "username": "other.one",
            "email": "o@example.com",
            "phone": "2025550199",
            "slug": "cloud9",
        },
    )
    assert taken.status_code == 409
    assert taken.json()["error"]["code"] == "slug_taken"
