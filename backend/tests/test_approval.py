"""A new shop stays pending until a super admin approves it."""

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from tests.test_admin import admin_headers
from tests.test_admin_setup import API, STORES, _body, _call


async def test_new_shop_waits_for_approval(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "new_shops_need_approval", True)
    headers = await admin_headers(client)
    made = (await client.post(API, json=_body(), headers=headers)).json()
    shop = f"{API}/{made['id']}"
    assert made["approved_at"] is None and made["trial_ends_at"] is None

    # The owner can log in, but only to see that the shop is waiting.
    login = await client.post(
        "/api/v1/auth/login", json={"login": _body()["username"], "password": _body()["password"]}
    )
    owner = login.json()
    me = await _call(client, "GET", owner, "auth/me")
    assert me["subscription"]["pending"] is True and me["subscription"]["blocked"] is True
    bearer = {"Authorization": f"Bearer {owner['access_token']}"}
    blocked = await client.get("/api/v1/products", headers=bearer)
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "pending_approval"

    # SaaS admins can still fill it.
    opened = (await client.post(f"{shop}/open-as-owner?setup_mode=true", headers=headers)).json()
    await _call(client, "GET", opened, "products")

    assert (await client.get(f"{API}?status=pending", headers=headers)).json()["total"] == 1
    assert (await client.get(f"{API}?status=active", headers=headers)).json()["total"] == 0

    approved = await client.post(f"{shop}/approve", headers=headers)
    assert approved.status_code == 200, approved.text
    assert approved.json()["approved_at"] and approved.json()["trial_ends_at"]
    await _call(client, "GET", owner, "products")
    me = await _call(client, "GET", owner, "auth/me")
    assert me["subscription"]["pending"] is False and me["subscription"]["days_left"] == 14
    # Approving again changes nothing.
    again = (await client.post(f"{shop}/approve", headers=headers)).json()
    assert again["trial_ends_at"] == approved.json()["trial_ends_at"]


async def test_activation_code_waits_for_approval(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "new_shops_need_approval", True)
    headers = await admin_headers(client)
    made = (await client.post(API, json=_body(stores=[STORES[0]]), headers=headers)).json()
    sheet = (await client.post(f"{API}/{made['id']}/setup/codes", json={}, headers=headers)).json()
    assert sheet["activate_url"].endswith("/activate")
    typed = {"code": sheet["codes"][0]["code"]}

    early = await client.post("/api/v1/registers/activate", json=typed)
    assert early.status_code == 403 and early.json()["error"]["code"] == "pending_approval"
    # The code was not used up: it works once the shop is approved.
    await client.post(f"{API}/{made['id']}/approve", headers=headers)
    assert (await client.post("/api/v1/registers/activate", json=typed)).status_code == 200
