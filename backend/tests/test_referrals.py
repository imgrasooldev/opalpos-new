"""Refer a shop: link, sign-up with the code, credit for both on the first payment."""

from httpx import AsyncClient

from tests.test_admin import admin_headers
from tests.test_invoices import BILLING
from tests.test_plans import shop

SECOND = {
    "business_name": "Smoke Hub",
    "owner_name": "Sam Two",
    "username": "sam.two",
    "email": "sam@example.com",
    "phone": "2025550177",
}
THIRD = {
    "business_name": "Vape Corner",
    "owner_name": "Kim Three",
    "username": "kim.three",
    "email": "kim@example.com",
    "phone": "2025550188",
}


async def credit(client: AsyncClient, owner: dict[str, str]) -> int:
    return int((await client.get("/api/v1/subscription/discount", headers=owner)).json()["credit_cents"])


async def test_referral_reward_on_first_payment(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, _ = await shop(client)
    mine = (await client.get("/api/v1/referrals", headers=owner)).json()
    code = mine["code"]
    assert len(code) == 8 and mine["link"].endswith(f"/register?ref={code}") and mine["reward_cents"] == 5000
    assert (await client.get("/api/v1/referrals", headers=owner)).json()["code"] == code  # stays the same

    new_owner, new_id = await shop(client, **SECOND, referral_code=code.lower())
    page = (await client.get("/api/v1/referrals", headers=owner)).json()
    assert page["signed_up"] == 1 and page["shops"][0]["name"] == "Smoke Hub"
    assert page["shops"][0]["status"] == "signed_up"

    # A wrong code doesn't stop a sign-up.
    await shop(client, **THIRD, referral_code="NOPE1234")

    await client.patch(
        f"/api/v1/admin/businesses/{new_id}/subscription", headers=admin, json={"status": "active"}
    )
    paid = await client.post(
        f"{BILLING}/payments",
        headers=admin,
        json={"business_id": new_id, "amount_cents": 5900, "method": "cash"},
    )
    assert paid.status_code in (200, 201), paid.text
    assert await credit(client, owner) == 5000 and await credit(client, new_owner) == 5000
    page = (await client.get("/api/v1/referrals", headers=owner)).json()
    assert page["rewarded"] == 1 and page["earned_cents"] == 5000

    # Only once.
    await client.post(
        f"{BILLING}/payments",
        headers=admin,
        json={"business_id": new_id, "amount_cents": 100, "method": "cash"},
    )
    assert await credit(client, owner) == 5000

    listed = (await client.get("/api/v1/admin/referrals", headers=admin)).json()
    assert listed["counts"]["rewarded"] == 1 and listed["credit_given_cents"] == 10000
    assert listed["items"][0]["referrer"] == "Test Mart" and listed["items"][0]["referred"] == "Smoke Hub"
    again = await client.post(
        f"/api/v1/admin/referrals/{listed['items'][0]['id']}", headers=admin, json={"action": "reject"}
    )
    assert again.status_code == 409


async def test_admin_settings_reward_now_and_reject(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, _ = await shop(client)
    code = (await client.get("/api/v1/referrals", headers=owner)).json()["code"]
    saved = await client.put(
        "/api/v1/admin/referrals/settings", headers=admin, json={"enabled": True, "reward_cents": 2500}
    )
    assert saved.status_code == 200
    await shop(client, **SECOND, referral_code=code)
    await shop(client, **THIRD, referral_code=code)
    items = (await client.get("/api/v1/admin/referrals", headers=admin)).json()["items"]
    by_name = {i["referred"]: i["id"] for i in items}
    ok = await client.post(
        f"/api/v1/admin/referrals/{by_name['Smoke Hub']}", headers=admin, json={"action": "reward"}
    )
    assert ok.status_code == 204
    no = await client.post(
        f"/api/v1/admin/referrals/{by_name['Vape Corner']}",
        headers=admin,
        json={"action": "reject", "note": "Same owner"},
    )
    assert no.status_code == 204
    assert await credit(client, owner) == 2500
    page = (await client.get("/api/v1/referrals", headers=owner)).json()
    assert page["signed_up"] == 1 and page["reward_cents"] == 2500  # rejected ones are hidden

    # Off: new codes are ignored at sign-up.
    await client.put(
        "/api/v1/admin/referrals/settings", headers=admin, json={"enabled": False, "reward_cents": 2500}
    )
    await shop(
        client,
        business_name="Late Shop",
        owner_name="Lee Four",
        username="lee.four",
        email="lee@example.com",
        phone="2025550166",
        referral_code=code,
    )
    assert (await client.get("/api/v1/admin/referrals", headers=admin)).json()["counts"]["all"] == 2
    log = (await client.get("/api/v1/admin/audit-log", headers=admin)).json()
    assert {"changed_referrals", "rewarded_referral", "rejected_referral"} <= {
        e["action"] for e in log["items"]
    }


async def test_only_owners_see_referrals(client: AsyncClient) -> None:
    from app.modules.auth.models import Role
    from tests.test_auth import register
    from tests.test_business import add_user, bearer

    owner = await register(client)
    cashier = await add_user(client, owner, Role.Cashier)
    assert (await client.get("/api/v1/referrals", headers=bearer(cashier))).status_code == 403
