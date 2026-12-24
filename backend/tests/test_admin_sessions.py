import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from app.core import mailer
from tests.test_admin import ADMIN_EMAIL, ADMIN_PASSWORD, admin_headers
from tests.test_admin_security import add_admin, auth, login_token

LOGIN = "/api/v1/admin/auth/login"
FIREFOX_MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.5; rv:132.0) Gecko/20100101 Firefox/132.0"


@pytest.fixture
def mails(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    sent: list[dict[str, str]] = []
    monkeypatch.setattr(
        mailer, "_send", lambda to, subject, body: sent.append({"to": to, "subject": subject, "body": body})
    )
    return sent


async def test_sessions_list_and_sign_out(client: AsyncClient) -> None:
    first = await admin_headers(client)
    second = auth(await login_token(client, ADMIN_EMAIL, ADMIN_PASSWORD))

    mine = (await client.get("/api/v1/admin/auth/sessions", headers=first)).json()
    assert len(mine) == 2 and sum(s["current"] for s in mine) == 1

    out = await client.post("/api/v1/admin/auth/sessions/sign-out-others", headers=first)
    assert out.json()["message"] == "Signed out 1 other browser."
    ended = await client.get("/api/v1/admin/auth/me", headers=second)
    assert ended.status_code == 401 and ended.json()["error"]["code"] == "session_ended"
    assert (await client.get("/api/v1/admin/auth/me", headers=first)).status_code == 200

    # A super admin can sign out another admin's browser.
    await add_admin("helper@example.com", "support")
    helper = auth(await login_token(client, "helper@example.com", "member-pass-123"))
    every = (await client.get("/api/v1/admin/security/sessions", headers=first)).json()
    theirs = next(s for s in every if s["admin_name"] == "Team Member")
    assert (await client.get("/api/v1/admin/security/sessions", headers=helper)).status_code == 403
    assert (
        await client.delete(f"/api/v1/admin/security/sessions/{theirs['id']}", headers=first)
    ).status_code == 204
    assert (await client.get("/api/v1/admin/auth/me", headers=helper)).status_code == 401


async def test_allowed_addresses(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    url = "/api/v1/admin/security/allowed-ips"
    current = (await client.get(url, headers=admin)).json()
    assert current["addresses"] == []
    me = current["your_address"]

    locked_out = await client.put(url, headers=admin, json={"addresses": ["203.0.113.0/24"]})
    assert locked_out.status_code == 422 and locked_out.json()["error"]["code"] == "would_lock_out"
    bad = await client.put(url, headers=admin, json={"addresses": ["not-an-ip"]})
    assert bad.status_code == 422

    saved = await client.put(url, headers=admin, json={"addresses": [me, "203.0.113.0/24"]})
    assert saved.status_code == 200, saved.text
    assert (await client.get("/api/v1/admin/stats", headers=admin)).status_code == 200

    # Pretend this address is no longer on the list: the panel and the login refuse.
    await client.put(url, headers=admin, json={"addresses": [me]})
    from app.core.database import SessionLocal
    from app.modules.platform.models import PlatformSetting

    async with SessionLocal() as session:
        row = await session.get(PlatformSetting, "admin_allowed_ips")
        assert row is not None
        row.value = ["203.0.113.0/24"]
        await session.commit()
    refused = await client.get("/api/v1/admin/stats", headers=admin)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "not_allowed_ip"
    login = await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert login.status_code == 403


async def test_new_device_email_and_admin_login_history(
    client: AsyncClient, mails: list[dict[str, str]]
) -> None:
    admin = await admin_headers(client)  # first login ever: no email
    await login_token(client, ADMIN_EMAIL, ADMIN_PASSWORD)  # same device and address: no email
    assert [m for m in mails if m["subject"] == "New sign-in to OpalPOS Admin"] == []

    response = await client.post(
        LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, headers={"User-Agent": FIREFOX_MAC}
    )
    assert response.status_code == 200
    alerts = [m for m in mails if m["subject"] == "New sign-in to OpalPOS Admin"]
    assert len(alerts) == 1 and alerts[0]["to"] == ADMIN_EMAIL
    assert "Firefox on Mac" in alerts[0]["body"]

    await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": "wrong-pass-123"})
    await client.post(LOGIN, json={"email": "nobody@example.com", "password": "wrong-pass-123"})
    history = (await client.get("/api/v1/admin/auth/logins", headers=admin)).json()
    assert [h["success"] for h in history[:2]] == [False, True]
    every = (await client.get("/api/v1/admin/security/logins", headers=admin)).json()
    assert all(h["login"] != "nobody@example.com" for h in every)  # not an admin: not kept


async def test_working_keeps_the_admin_signed_in(client: AsyncClient) -> None:
    from app.core.database import SessionLocal
    from app.modules.admin.models import AdminSession

    headers = await admin_headers(client)
    url = "/api/v1/admin/auth/renew"
    sid = uuid.UUID((await client.get("/api/v1/admin/auth/sessions", headers=headers)).json()[0]["id"])

    async def signed_in_since(hours: float) -> None:
        async with SessionLocal() as session:
            row = await session.get(AdminSession, sid)
            assert row is not None
            row.created_at = datetime.now(UTC) - timedelta(hours=hours)
            await session.commit()

    # Same browser, two more hours.
    renewed = await client.post(url, headers=headers)
    assert renewed.status_code == 200 and renewed.json()["expires_in"] == 120 * 60
    newer = auth(renewed.json()["access_token"])
    mine = (await client.get("/api/v1/admin/auth/sessions", headers=newer)).json()
    assert len(mine) == 1 and mine[0]["current"]

    # Never past 12 hours after the log-in.
    await signed_in_since(11.5)
    late = await client.post(url, headers=newer)
    assert late.status_code == 200 and 28 * 60 <= late.json()["expires_in"] <= 30 * 60
    await signed_in_since(12)
    over = await client.post(url, headers=newer)
    assert over.status_code == 401 and over.json()["error"]["code"] == "session_ended"

    # A signed-out browser can't come back.
    await signed_in_since(1)
    assert (await client.post("/api/v1/admin/auth/logout", headers=newer)).status_code == 204
    assert (await client.post(url, headers=headers)).status_code == 401
    assert (await client.post(url)).status_code == 401
