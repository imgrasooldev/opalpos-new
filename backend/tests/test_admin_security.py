"""SaaS admin security: lockout, two-step login, password change, roles and the admin team."""

import pyotp
from httpx import AsyncClient

from app.core.database import SessionLocal
from app.modules.admin import service as admin_service
from tests.test_admin import ADMIN_EMAIL, ADMIN_PASSWORD, admin_headers
from tests.test_auth import register

LOGIN = "/api/v1/admin/auth/login"


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def add_admin(email: str, role: str, password: str = "member-pass-123") -> dict[str, str]:
    async with SessionLocal() as session:
        await admin_service.create_admin(session, "Team Member", email, password, role)
    return {"email": email, "password": password}


async def login_token(client: AsyncClient, email: str, password: str) -> str:
    response = await client.post(LOGIN, json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


async def test_lockout_after_five_wrong_passwords(client: AsyncClient) -> None:
    await admin_headers(client)
    for _ in range(5):
        wrong = await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": "nope-nope"})
        assert wrong.status_code == 401
    locked = await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "locked"


async def test_two_step_login_flow(client: AsyncClient) -> None:
    headers = await admin_headers(client)

    setup = (await client.post("/api/v1/admin/auth/2fa/setup", headers=headers)).json()
    assert setup["qr_svg"].startswith("<svg")
    totp = pyotp.TOTP(setup["secret"])

    bad = await client.post("/api/v1/admin/auth/2fa/enable", json={"code": "000000"}, headers=headers)
    if totp.now() != "000000":
        assert bad.status_code == 401
    enabled = await client.post("/api/v1/admin/auth/2fa/enable", json={"code": totp.now()}, headers=headers)
    assert enabled.status_code == 200, enabled.text
    recovery = enabled.json()["codes"]
    assert len(recovery) == 8

    me = (await client.get("/api/v1/admin/auth/me", headers=headers)).json()
    assert me["totp_enabled"] is True
    assert me["recovery_codes_left"] == 8

    # Password alone is no longer enough.
    step1 = (await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})).json()
    assert step1["mfa_required"] is True
    assert step1["access_token"] is None
    # The ticket is not a session.
    assert (await client.get("/api/v1/admin/stats", headers=auth(step1["mfa_token"]))).status_code == 401

    step2 = await client.post(
        "/api/v1/admin/auth/mfa", json={"mfa_token": step1["mfa_token"], "code": totp.now()}
    )
    assert step2.status_code == 200, step2.text
    assert (
        await client.get("/api/v1/admin/stats", headers=auth(step2.json()["access_token"]))
    ).status_code == 200

    # A recovery code works once.
    ticket = (await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})).json()[
        "mfa_token"
    ]
    used = await client.post(
        "/api/v1/admin/auth/mfa", json={"mfa_token": ticket, "code": recovery[0].upper()}
    )
    assert used.status_code == 200
    ticket = (await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})).json()[
        "mfa_token"
    ]
    again = await client.post("/api/v1/admin/auth/mfa", json={"mfa_token": ticket, "code": recovery[0]})
    assert again.status_code == 401

    off = await client.post(
        "/api/v1/admin/auth/2fa/disable",
        json={"password": ADMIN_PASSWORD, "code": totp.now()},
        headers=headers,
    )
    assert off.status_code == 204
    plain = (await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})).json()
    assert plain["access_token"]


async def test_change_password_signs_out_other_sessions(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    other = auth(await login_token(client, ADMIN_EMAIL, ADMIN_PASSWORD))

    wrong = await client.post(
        "/api/v1/admin/auth/password",
        json={"current_password": "not-it", "new_password": "a-new-admin-pass"},
        headers=headers,
    )
    assert wrong.status_code == 400

    changed = await client.post(
        "/api/v1/admin/auth/password",
        json={"current_password": ADMIN_PASSWORD, "new_password": "a-new-admin-pass"},
        headers=headers,
    )
    assert changed.status_code == 200
    fresh = auth(changed.json()["access_token"])
    assert (await client.get("/api/v1/admin/auth/me", headers=fresh)).status_code == 200
    assert (await client.get("/api/v1/admin/auth/me", headers=other)).status_code == 401


async def test_roles_limit_what_admins_can_do(client: AsyncClient) -> None:
    await register(client)
    headers = await admin_headers(client)
    business_id = (await client.get("/api/v1/admin/businesses", headers=headers)).json()["items"][0]["id"]

    billing = await add_admin("billing@example.com", "billing")
    support = await add_admin("support@example.com", "support")
    billing_h = auth(await login_token(client, **billing))
    support_h = auth(await login_token(client, **support))

    # Everyone can look.
    assert (await client.get(f"/api/v1/admin/businesses/{business_id}", headers=billing_h)).status_code == 200
    # Billing can't change shops; support can.
    assert (
        await client.post(f"/api/v1/admin/businesses/{business_id}/open-as-owner", headers=billing_h)
    ).status_code == 403
    assert (
        await client.post(f"/api/v1/admin/businesses/{business_id}/open-as-owner", headers=support_h)
    ).status_code == 200
    # Only super admins delete businesses or see the team.
    assert (
        await client.delete(f"/api/v1/admin/businesses/{business_id}", headers=support_h)
    ).status_code == 403
    assert (await client.get("/api/v1/admin/admins", headers=support_h)).status_code == 403


async def test_admin_team(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    me_id = (await client.get("/api/v1/admin/auth/me", headers=headers)).json()["id"]

    created = await client.post(
        "/api/v1/admin/admins",
        json={
            "name": "Sam Support",
            "email": "Sam@Example.com",
            "role": "support",
            "password": "support-pass-1",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    sam = created.json()
    assert sam["email"] == "sam@example.com"
    duplicate = await client.post(
        "/api/v1/admin/admins",
        json={
            "name": "Sam Again",
            "email": "sam@example.com",
            "role": "billing",
            "password": "support-pass-1",
        },
        headers=headers,
    )
    assert duplicate.status_code == 409

    sam_h = auth(await login_token(client, "sam@example.com", "support-pass-1"))
    # Changing the role signs Sam out so the new rights apply at once.
    promoted = await client.patch(
        f"/api/v1/admin/admins/{sam['id']}", json={"role": "billing"}, headers=headers
    )
    assert promoted.json()["role"] == "billing"
    assert (await client.get("/api/v1/admin/auth/me", headers=sam_h)).status_code == 401

    # Can't change yourself, and the last super admin stays.
    self_change = await client.patch(
        f"/api/v1/admin/admins/{me_id}", json={"role": "support"}, headers=headers
    )
    assert self_change.status_code == 409

    # Name, email and a new password: Sam is signed out and logs in with the new ones.
    sam_h = auth(await login_token(client, "sam@example.com", "support-pass-1"))
    edited = await client.patch(
        f"/api/v1/admin/admins/{sam['id']}",
        json={"name": "Sam Rivera", "email": "Sam.Rivera@Example.com", "password": "new-support-pass"},
        headers=headers,
    )
    assert edited.status_code == 200, edited.text
    assert (edited.json()["name"], edited.json()["email"]) == ("Sam Rivera", "sam.rivera@example.com")
    assert (await client.get("/api/v1/admin/auth/me", headers=sam_h)).status_code == 401
    old = await client.post(LOGIN, json={"email": "sam@example.com", "password": "support-pass-1"})
    assert old.status_code == 401
    await login_token(client, "sam.rivera@example.com", "new-support-pass")
    taken = await client.patch(
        f"/api/v1/admin/admins/{sam['id']}", json={"email": ADMIN_EMAIL}, headers=headers
    )
    assert taken.status_code == 409
    own_password = await client.patch(
        f"/api/v1/admin/admins/{me_id}", json={"password": "my-new-password-1"}, headers=headers
    )
    assert own_password.status_code == 409

    off = await client.patch(f"/api/v1/admin/admins/{sam['id']}", json={"is_active": False}, headers=headers)
    assert off.json()["is_active"] is False
    blocked = await client.post(
        LOGIN, json={"email": "sam.rivera@example.com", "password": "new-support-pass"}
    )
    assert blocked.status_code == 401

    team = (await client.get("/api/v1/admin/admins", headers=headers)).json()["items"]
    assert len(team) == 2
