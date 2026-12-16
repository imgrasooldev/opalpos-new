import pytest
from httpx import AsyncClient

from app.core import mailer, sms
from app.core.database import SessionLocal
from app.modules.monitoring.models import EmailLog
from tests.test_admin import admin_headers
from tests.test_alerts import run, worker_alive
from tests.test_auth import register

URL = "/api/v1/admin/emails/templates"


@pytest.fixture
def mails(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    sent: list[dict[str, str]] = []
    monkeypatch.setattr(
        mailer, "_send", lambda to, subject, body: sent.append({"to": to, "subject": subject, "body": body})
    )
    return sent


@pytest.fixture
def texts(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    sent: list[tuple[str, str]] = []

    def fake(to: str, body: str) -> bool:
        sent.append((to, body))
        return True

    monkeypatch.setattr(sms, "_send", fake)
    return sent


async def test_reword_the_welcome_email(client: AsyncClient, mails: list[dict[str, str]]) -> None:
    admin = await admin_headers(client)
    listed = (await client.get(URL, headers=admin)).json()
    welcome = next(t for t in listed if t["key"] == "welcome")
    assert welcome["customized"] is False and "login_url" in welcome["required"]

    unknown = await client.put(
        f"{URL}/welcome", headers=admin, json={"subject": "Hi {nickname}", "body": "  {login_url}"}
    )
    assert unknown.status_code == 422 and unknown.json()["error"]["code"] == "unknown_placeholder"
    missing = await client.put(f"{URL}/welcome", headers=admin, json={"subject": "Hi", "body": "Welcome!"})
    assert missing.json()["error"]["code"] == "missing_placeholder"

    body = "Howdy {owner_name}!\n\n{shop_name} is live:\n\n  {login_url}\n\nThe OpalPOS crew"
    saved = await client.put(
        f"{URL}/welcome", headers=admin, json={"subject": "{shop_name} is live", "body": body}
    )
    assert saved.status_code == 200 and saved.json()["customized"] is True

    preview = (
        await client.post(
            f"{URL}/welcome/preview", headers=admin, json={"subject": "{shop_name} is live", "body": body}
        )
    ).json()
    assert preview["subject"] == "Cloud Nine Vapes is live" and "<html" in preview["html"].lower()

    await register(client)
    welcome_mail = next(m for m in mails if m["subject"].endswith("is live"))
    assert welcome_mail["body"].startswith("Howdy ") and "The OpalPOS crew" in welcome_mail["body"]

    test = await client.post(
        f"{URL}/welcome/test", headers=admin, json={"subject": "{shop_name} is live", "body": body}
    )
    assert test.status_code == 200 and test.json()["subject"] == "[Test] Cloud Nine Vapes is live"

    back = await client.delete(f"{URL}/welcome", headers=admin)
    assert back.json()["customized"] is False and back.json()["subject"].startswith("Welcome to OpalPOS")
    log = (await client.get("/api/v1/admin/audit-log", headers=admin)).json()
    assert {"changed_email_template", "reset_email_template"} <= {e["action"] for e in log["items"]}


def test_phone_numbers() -> None:
    assert sms.normalize("(202) 555-0101") == "+12025550101"
    assert sms.normalize("1 202 555 0101") == "+12025550101"
    assert sms.normalize("+44 20 7946 0958") == "+442079460958"
    assert sms.normalize("555-0101") is None


async def test_sms_test_and_critical_alert_by_sms(
    client: AsyncClient, mails: list[dict[str, str]], texts: list[tuple[str, str]]
) -> None:
    admin = await admin_headers(client)
    page = (await client.get("/api/v1/admin/emails/sms", headers=admin)).json()
    assert page["setup"]["configured"] is False and page["items"] == []

    bad = await client.post("/api/v1/admin/emails/sms/test", headers=admin, json={"to": "555-0101"})
    assert bad.status_code == 422
    sent = await client.post("/api/v1/admin/emails/sms/test", headers=admin, json={"to": "(202) 555-0101"})
    assert sent.status_code == 200 and sent.json()["status"] == "sent" and sent.json()["to"] == "+12025550101"

    saved = await client.put(
        "/api/v1/admin/monitoring/alerts/settings", headers=admin, json={"sms_to": ["202-555-0199"]}
    )
    assert saved.json()["sms_to"] == ["+12025550199"]
    await worker_alive()
    async with SessionLocal() as session:
        for _ in range(3):
            session.add(EmailLog(to="x@example.com", subject="Code", status="failed", error="535"))
        await session.commit()
    await run()
    assert any(to == "+12025550199" and "OpalPOS ALERT: Emails are failing" in body for to, body in texts)
