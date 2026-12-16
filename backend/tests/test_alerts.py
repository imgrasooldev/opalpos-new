from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import update

from app.core import mailer
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.modules.monitoring import alerts
from app.modules.monitoring.models import EmailLog, ErrorEvent, JobRun
from tests.test_admin import admin_headers

ADMIN = "/api/v1/admin/monitoring/alerts"


@pytest.fixture
def mails(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    sent: list[dict[str, str]] = []
    monkeypatch.setattr(
        mailer, "_send", lambda to, subject, body: sent.append({"to": to, "subject": subject, "body": body})
    )
    return sent


async def worker_alive() -> None:
    async with SessionLocal() as session:
        session.add(JobRun(name="heartbeat", last_finished_at=datetime.now(UTC), last_ok=True, runs=1))
        await session.commit()


async def run() -> str:
    async with SessionLocal() as session:
        return await alerts.run_checks(session)


async def test_failing_emails_open_and_resolve_an_alert(
    client: AsyncClient, mails: list[dict[str, str]]
) -> None:
    admin = await admin_headers(client)
    await worker_alive()
    async with SessionLocal() as session:
        for _ in range(3):
            session.add(
                EmailLog(to="x@example.com", subject="Code", status="failed", error="535 auth failed")
            )
        await session.commit()

    assert "1 new" in await run()
    page = (await client.get(ADMIN, headers=admin)).json()
    assert [a["key"] for a in page["open"]] == ["email_down"]
    assert "535 auth failed" in page["open"][0]["detail"]
    assert page["sends_to"] == ["admin@example.com"]
    alert_mails = [m for m in mails if m["subject"].startswith("[OpalPOS alert]")]
    assert len(alert_mails) == 1 and "535" in alert_mails[0]["body"]
    bell = await client.get("/api/v1/admin/notifications", headers=admin)
    assert bell.status_code == 200 and any(n["title"] == "Emails are failing" for n in bell.json()["items"])

    assert "0 new" in await run()  # still failing: no second email
    assert len([m for m in mails if m["subject"].startswith("[OpalPOS alert]")]) == 1

    async with SessionLocal() as session:
        await session.execute(update(EmailLog).values(created_at=datetime.now(UTC) - timedelta(hours=1)))
        await session.commit()
    assert "1 resolved" in await run()
    assert any(m["subject"].startswith("[OpalPOS resolved]") for m in mails)
    page = (await client.get(ADMIN, headers=admin)).json()
    assert page["open"] == [] and page["recent"][0]["resolved_at"]


async def test_site_down_twice_then_status_page(
    client: AsyncClient, mails: list[dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    await admin_headers(client)
    await worker_alive()
    monkeypatch.setattr(get_settings(), "app_domain", "app.example.com")
    answer: list[tuple[str, str]] = [("down", "No answer (URLError)")]

    async def fake(url: str) -> tuple[str, str]:
        return answer[0]

    monkeypatch.setattr(alerts, "check_url", fake)

    await run()  # first failure: not yet
    assert (await client.get("/api/v1/status")).json()["incidents"] == []
    await run()
    status = await client.get("/api/v1/status")
    assert status.status_code == 503
    body = status.json()
    assert body["overall"] == "outage"
    assert body["incidents"][0]["title"] == "The point of sale app is not loading"
    app = next(c for c in body["components"] if c["key"] == "app")
    assert app["status"] == "outage" and len(app["days"]) == 90 and app["uptime"] == 0

    answer[0] = ("ok", "Answered in 80 ms")
    await run()
    fine = await client.get("/api/v1/status")
    assert fine.status_code == 200 and fine.json()["overall"] == "operational"
    assert fine.json()["incidents"][0]["resolved_at"]


async def test_new_error_alert_settings_and_test(client: AsyncClient, mails: list[dict[str, str]]) -> None:
    admin = await admin_headers(client)
    await worker_alive()
    async with SessionLocal() as session:
        session.add(
            ErrorEvent(
                fingerprint="abcdef0123456789",
                method="GET",
                route="/api/v1/items",
                path="/api/v1/items",
                error_type="KeyError",
                message="boom",
                traceback="...",
            )
        )
        await session.commit()
    await run()
    page = (await client.get(ADMIN, headers=admin)).json()
    assert page["open"][0]["title"] == "New server error: KeyError on /api/v1/items"
    assert page["open"][0]["public"] is False

    saved = await client.put(
        f"{ADMIN}/settings",
        headers=admin,
        json={"email_to": ["oncall@example.com"], "errors_per_15m": 5, "email_failures_per_30m": 2},
    )
    assert saved.status_code == 200, saved.text
    sent = await client.post(f"{ADMIN}/test", headers=admin)
    assert sent.json() == ["oncall@example.com"]
    assert any(m["to"] == "oncall@example.com" and "Test alert" in m["subject"] for m in mails)
    bad = await client.put(f"{ADMIN}/settings", headers=admin, json={"email_to": ["not-an-email"]})
    assert bad.status_code == 422
