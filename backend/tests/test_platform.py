from httpx import AsyncClient

from tests.test_admin import admin_headers
from tests.test_admin_security import add_admin, auth, login_token
from tests.test_auth import REGISTER, register
from tests.test_plans import shop

SETTINGS = "/api/v1/admin/settings"
FLAGS = "/api/v1/admin/feature-flags"
AUDIT = "/api/v1/admin/audit-log"


async def test_settings_default_to_config(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    body = (await client.get(SETTINGS, headers=admin)).json()
    assert body["signups_open"] is True
    assert body["trial_days"] == 14
    assert body["trial_plan_code"] == "growth"
    assert body["banner_enabled"] is False
    status = (await client.get("/api/v1/platform/status")).json()
    assert status == {"signups_open": True, "banner": None}


async def test_closed_signups_block_register_but_not_admin_add(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    response = await client.patch(SETTINGS, headers=admin, json={"signups_open": False})
    assert response.status_code == 200
    assert (await client.get("/api/v1/platform/status")).json()["signups_open"] is False

    blocked = await client.post("/api/v1/auth/register", json=REGISTER)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "signups_closed"

    added = await client.post(
        "/api/v1/admin/businesses",
        headers=admin,
        json={
            "business_name": "Admin Made Shop",
            "owner_name": "Owner",
            "username": "made.owner",
            "email": "made@example.com",
            "password": "owner-pass-123",
            "timezone": "America/Chicago",
        },
    )
    assert added.status_code == 201, added.text


async def test_trial_days_and_plan_come_from_settings(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    await client.get("/api/v1/admin/plans", headers=admin)  # makes the default plans
    response = await client.patch(SETTINGS, headers=admin, json={"trial_days": 30, "trial_plan_code": "pro"})
    assert response.status_code == 200, response.text
    headers, _ = await shop(client)
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["subscription"]["days_left"] == 30
    assert me["subscription"]["plan_name"] == "Pro"

    unknown = await client.patch(SETTINGS, headers=admin, json={"trial_plan_code": "nope"})
    assert unknown.status_code == 422


async def test_banner_shows_only_when_on_with_a_message(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    empty = await client.patch(SETTINGS, headers=admin, json={"banner_enabled": True})
    assert empty.status_code == 422
    response = await client.patch(
        SETTINGS,
        headers=admin,
        json={
            "banner_enabled": True,
            "banner_message": " Updates tonight 11 PM ET. ",
            "banner_level": "warning",
        },
    )
    assert response.status_code == 200
    banner = (await client.get("/api/v1/platform/status")).json()["banner"]
    assert banner == {"message": "Updates tonight 11 PM ET.", "level": "warning", "link": None}
    await client.patch(SETTINGS, headers=admin, json={"banner_enabled": False})
    assert (await client.get("/api/v1/platform/status")).json()["banner"] is None


async def test_only_super_admins_change_settings_and_flags(client: AsyncClient) -> None:
    await admin_headers(client)
    member = await add_admin("support@example.com", "support")
    token = auth(await login_token(client, member["email"], member["password"]))
    assert (await client.get(SETTINGS, headers=token)).status_code == 200
    assert (await client.patch(SETTINGS, headers=token, json={"signups_open": False})).status_code == 403
    flag = {"key": "new_reports", "name": "New reports"}
    assert (await client.post(FLAGS, headers=token, json=flag)).status_code == 403
    assert (await client.get(AUDIT, headers=token)).status_code == 403


async def test_feature_flags_for_everyone_nobody_or_selected_shops(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    first, first_id = await shop(client)
    second_tokens = await register(
        client,
        business_name="Corner Shop",
        owner_name="Two",
        username="two",
        email="two@example.com",
        phone="2025550111",
    )
    second = auth(second_tokens["access_token"])

    created = await client.post(
        FLAGS,
        headers=admin,
        json={"key": "loyalty", "name": "Loyalty points", "rollout": "selected", "shop_ids": [first_id]},
    )
    assert created.status_code == 201, created.text
    flag = created.json()
    assert [s["id"] for s in flag["shops"]] == [first_id]
    duplicate = await client.post(FLAGS, headers=admin, json={"key": "loyalty", "name": "Again"})
    assert duplicate.status_code == 409

    assert (await client.get("/api/v1/features", headers=first)).json() == {"features": ["loyalty"]}
    assert (await client.get("/api/v1/features", headers=second)).json() == {"features": []}

    await client.patch(f"{FLAGS}/{flag['id']}", headers=admin, json={"rollout": "everyone"})
    assert (await client.get("/api/v1/features", headers=second)).json() == {"features": ["loyalty"]}

    await client.patch(f"{FLAGS}/{flag['id']}", headers=admin, json={"rollout": "nobody"})
    assert (await client.get("/api/v1/features", headers=first)).json() == {"features": []}

    assert (await client.delete(f"{FLAGS}/{flag['id']}", headers=admin)).status_code == 204
    assert (await client.get(FLAGS, headers=admin)).json() == []


async def test_audit_log_has_platform_and_shop_actions_with_filters(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    _, business_id = await shop(client)
    await client.patch(SETTINGS, headers=admin, json={"signups_open": False})
    await client.post(FLAGS, headers=admin, json={"key": "beta_ui", "name": "Beta screens"})
    await client.patch(
        f"/api/v1/admin/businesses/{business_id}", headers=admin, json={"name": "Renamed Smoke Shop"}
    )
    await client.post(
        "/api/v1/admin/admins",
        headers=admin,
        json={
            "name": "New Member",
            "email": "member@example.com",
            "role": "billing",
            "password": "member-pass-123",
        },
    )

    log = (await client.get(AUDIT, headers=admin)).json()
    actions = [item["action"] for item in log["items"]]
    for action in ("signed_in", "changed_settings", "created_flag", "edited_business", "added_admin"):
        assert action in actions
    settings_row = next(item for item in log["items"] if item["action"] == "changed_settings")
    assert settings_row["detail"] == "sign-ups closed"
    assert settings_row["business_name"] is None
    assert "changed_settings" in log["actions"]
    assert {a["name"] for a in log["admins"]} == {"Platform Admin", "New Member"}

    shops_only = (await client.get(AUDIT, headers=admin, params={"scope": "shops"})).json()
    assert {item["action"] for item in shops_only["items"]} == {"edited_business"}
    one = (await client.get(AUDIT, headers=admin, params={"action": "created_flag"})).json()
    assert one["total"] == 1 and "Beta screens" in one["items"][0]["detail"]
    searched = (await client.get(AUDIT, headers=admin, params={"q": "member@example"})).json()
    assert [item["action"] for item in searched["items"]] == ["added_admin"]


async def test_stats_count_shops_per_subscription_status(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    await shop(client)
    counts = (await client.get("/api/v1/admin/stats", headers=admin)).json()["status_counts"]
    assert counts == {"trialing": 1, "active": 0, "past_due": 0, "unpaid": 0, "expired": 0, "canceled": 0}


async def test_banner_link_is_never_a_script_or_another_site_s_path(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    for bad in ["javascript:alert(1)", "data:text/html,x", "//evil.com/x", "http://plain.example.com"]:
        response = await client.patch(SETTINGS, headers=admin, json={"banner_link": bad})
        assert response.status_code == 422, bad
    for good in ["https://status.example.com", "/support"]:
        assert (await client.patch(SETTINGS, headers=admin, json={"banner_link": good})).status_code == 200
