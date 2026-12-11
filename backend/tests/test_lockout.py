# ruff: noqa: F811  (outbox is a pytest fixture imported from test_password_reset)
"""Lockouts: 5 wrong tries lock the account, for shops, admins, 2-step codes, PINs and reset codes."""

import asyncio

from httpx import AsyncClient

from tests.test_admin import ADMIN_EMAIL, ADMIN_PASSWORD, admin_headers
from tests.test_auth import REGISTER, register
from tests.test_password_reset import code_in, outbox  # noqa: F401  (fixture)

LOGIN = "/api/v1/auth/login"
ADMIN_LOGIN = "/api/v1/admin/auth/login"


def shop_login(password: str, login: str = "owner.one") -> dict[str, str]:
    return {"login": login, "password": password, "device_name": "Web"}


async def test_five_wrong_passwords_lock_a_shop_login(client: AsyncClient) -> None:
    await register(client)
    for _ in range(5):
        assert (await client.post(LOGIN, json=shop_login("wrong-wrong"))).status_code == 401
    locked = await client.post(LOGIN, json=shop_login(REGISTER["password"]))
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "locked"
    assert "min" in locked.json()["error"]["message"]


async def test_a_right_password_clears_the_count(client: AsyncClient) -> None:
    await register(client)
    for _ in range(4):
        await client.post(LOGIN, json=shop_login("wrong-wrong"))
    assert (await client.post(LOGIN, json=shop_login(REGISTER["password"]))).status_code == 200
    for _ in range(4):
        assert (await client.post(LOGIN, json=shop_login("wrong-wrong"))).status_code == 401
    assert (await client.post(LOGIN, json=shop_login(REGISTER["password"]))).status_code == 200


async def test_unknown_names_lock_the_same_way(client: AsyncClient) -> None:
    for _ in range(5):
        assert (await client.post(LOGIN, json=shop_login("x-x-x-x-x", "nobody.here"))).status_code == 401
    assert (await client.post(LOGIN, json=shop_login("x-x-x-x-x", "nobody.here"))).status_code == 429


async def test_a_burst_of_requests_cannot_slip_past_the_limit(client: AsyncClient) -> None:
    await register(client)
    answers = await asyncio.gather(*[client.post(LOGIN, json=shop_login("wrong-wrong")) for _ in range(12)])
    codes = sorted(a.status_code for a in answers)
    assert codes.count(401) <= 5
    assert (await client.post(LOGIN, json=shop_login(REGISTER["password"]))).status_code == 429


async def test_admin_two_step_count_is_not_reset_by_the_password(client: AsyncClient) -> None:
    import pyotp
    from sqlalchemy import select

    from app.core.database import SessionLocal
    from app.modules.admin.models import PlatformAdmin

    await admin_headers(client)
    async with SessionLocal() as session:
        admin = await session.scalar(select(PlatformAdmin).where(PlatformAdmin.email == ADMIN_EMAIL))
        assert admin
        admin.totp_secret = pyotp.random_base32()
        admin.totp_enabled = True
        await session.commit()
    for _ in range(5):
        ticket = (
            await client.post(ADMIN_LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
        ).json()
        wrong = await client.post(
            "/api/v1/admin/auth/mfa", json={"mfa_token": ticket["mfa_token"], "code": "000000"}
        )
        assert wrong.status_code in (400, 401)
    ticket = (await client.post(ADMIN_LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})).json()
    locked = await client.post(
        "/api/v1/admin/auth/mfa", json={"mfa_token": ticket["mfa_token"], "code": "123456"}
    )
    assert locked.status_code == 429


async def test_admin_forgot_and_reset_password(client: AsyncClient, outbox: list[dict[str, str]]) -> None:
    old = await admin_headers(client)
    unknown = await client.post("/api/v1/admin/auth/password/forgot", json={"email": "nobody@example.com"})
    known = await client.post("/api/v1/admin/auth/password/forgot", json={"email": ADMIN_EMAIL})
    assert unknown.json() == known.json()  # nobody learns which emails are admins
    assert len(outbox) == 1 and outbox[0]["to"] == ADMIN_EMAIL
    code = code_in(outbox[0])
    bad = await client.post(
        "/api/v1/admin/auth/password/reset",
        json={
            "email": ADMIN_EMAIL,
            "code": "000000" if code != "000000" else "111111",
            "password": "new-admin-pass",
        },
    )
    assert bad.status_code == 400
    ok = await client.post(
        "/api/v1/admin/auth/password/reset",
        json={"email": ADMIN_EMAIL, "code": code, "password": "new-admin-pass"},
    )
    assert ok.status_code == 204, ok.text
    assert (await client.get("/api/v1/admin/auth/me", headers=old)).status_code == 401  # signed out
    assert (
        await client.post(ADMIN_LOGIN, json={"email": ADMIN_EMAIL, "password": "new-admin-pass"})
    ).status_code == 200
    again = await client.post(
        "/api/v1/admin/auth/password/reset",
        json={"email": ADMIN_EMAIL, "code": code, "password": "other-pass-123"},
    )
    assert again.status_code == 400  # a code works once


async def test_shop_reset_ends_open_sessions(client: AsyncClient, outbox: list[dict[str, str]]) -> None:
    tokens = await register(client)
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 200
    await client.post("/api/v1/auth/password/forgot", json={"login": "owner.one"})
    code = code_in(outbox[-1])
    reset = await client.post(
        "/api/v1/auth/password/reset", json={"login": "owner.one", "code": code, "password": "brand-new-pass"}
    )
    assert reset.status_code == 204
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401


async def test_forgot_password_cannot_bomb_an_inbox(
    client: AsyncClient, outbox: list[dict[str, str]]
) -> None:
    await register(client)
    answers = [
        await client.post("/api/v1/auth/password/forgot", json={"login": "owner.one"}) for _ in range(5)
    ]
    assert [a.status_code for a in answers[:3]] == [200, 200, 200]
    assert answers[3].status_code == 429
    assert len(outbox) == 3


async def test_hidden_control_characters_are_refused(client: AsyncClient) -> None:
    nul = await client.post(LOGIN, json=shop_login("x", "ab\u0000c"))
    assert nul.status_code == 422 and nul.json()["error"]["code"] == "bad_characters"
    bidi = await client.post(LOGIN, json=shop_login("x", "abc‮gpj"))
    assert bidi.status_code == 422
    assert (await client.get("/api/v1/stores/a%00b")).status_code == 422


async def test_huge_bodies_are_refused(client: AsyncClient) -> None:
    big = await client.post(
        LOGIN, content=b'{"login":"' + b"a" * 100_000 + b'"}', headers={"content-type": "application/json"}
    )
    assert big.status_code == 413
