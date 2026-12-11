import smtplib

from httpx import AsyncClient

from app.core import mailer
from tests.test_admin import admin_headers
from tests.test_admin_security import add_admin, auth, login_token
from tests.test_auth import register

EMAILS = "/api/v1/admin/emails"


async def test_every_email_is_logged_without_its_body(client: AsyncClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    admin = await admin_headers(client)
    await register(client)
    # Password reset: the code is in the body, which is never stored.
    await client.post("/api/v1/auth/password/forgot", json={"login": "owner@example.com"})
    page = (await client.get(EMAILS, headers=admin)).json()
    assert page["setup"]["configured"] is False
    row = page["items"][0]
    assert row["to"] == "owner@example.com"
    assert row["status"] == "not_sent"
    assert "body" not in row

    def broken(to: str, subject: str, body: str) -> bool:
        raise smtplib.SMTPAuthenticationError(535, b"bad login")

    monkeypatch.setattr(mailer, "_send", broken)
    failed = await client.post(f"{EMAILS}/test", headers=admin, json={"to": "me@example.com"})
    assert failed.status_code == 200, failed.text
    assert failed.json()["status"] == "failed"
    assert "bad login" in failed.json()["error"]

    monkeypatch.setattr(mailer, "_send", lambda to, subject, body: True)
    ok = (await client.post(f"{EMAILS}/test", headers=admin, json={"to": "me@example.com"})).json()
    assert ok["status"] == "sent"

    filtered = (await client.get(EMAILS, headers=admin, params={"status": "failed"})).json()
    assert [r["to"] for r in filtered["items"]] == ["me@example.com"]
    # The welcome email and the reset code.
    assert (await client.get(EMAILS, headers=admin, params={"q": "owner@"})).json()["total"] == 2
    # ... plus the "new shop" email to the admin.
    assert page["counts_7d"] == {"not_sent": 3}


async def test_only_super_admins_send_test_emails(client: AsyncClient) -> None:
    await add_admin("helper@example.com", "support")
    support = auth(await login_token(client, "helper@example.com", "member-pass-123"))
    assert (await client.get(EMAILS, headers=support)).status_code == 200
    assert (
        await client.post(f"{EMAILS}/test", headers=support, json={"to": "a@example.com"})
    ).status_code == 403
    await add_admin("money@example.com", "billing")
    billing = auth(await login_token(client, "money@example.com", "member-pass-123"))
    assert (await client.get(EMAILS, headers=billing)).status_code == 403
