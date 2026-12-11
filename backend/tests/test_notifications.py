import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient

from app.core import mailer
from app.core.database import SessionLocal
from app.modules.business.models import Business
from app.modules.monitoring import jobs
from tests.test_admin import admin_headers
from tests.test_admin_security import add_admin, auth, login_token
from tests.test_auth import register
from tests.test_plans import end_trial, shop


def capture_emails(monkeypatch) -> list[tuple[str, str]]:  # type: ignore[no-untyped-def]
    sent: list[tuple[str, str]] = []
    # Sign-up emails (welcome, "new shop") are left out: these tests are about the later ones.
    monkeypatch.setattr(
        mailer,
        "_send",
        lambda to, subject, body: (
            None if subject.startswith(("Welcome to OpalPOS", "New shop:")) else sent.append((to, subject))
        ),
    )
    return sent


async def test_admins_hear_about_new_shops_and_can_mark_read(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    await register(client)

    inbox = (await client.get("/api/v1/admin/notifications", headers=admin)).json()
    assert inbox["unread"] == 1
    item = inbox["items"][0]
    assert item["kind"] == "new_shop"
    assert item["link"].startswith("/admin/businesses/")

    read = await client.post(f"/api/v1/admin/notifications/{item['id']}/read", headers=admin)
    assert read.status_code == 204
    assert (await client.get("/api/v1/admin/notifications", headers=admin)).json()["unread"] == 0


async def test_trial_reminder_is_sent_once_and_emailed(client: AsyncClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    sent = capture_emails(monkeypatch)
    headers, business_id = await shop(client)
    async with SessionLocal() as session:
        business = await session.get(Business, uuid.UUID(business_id))
        assert business is not None
        business.trial_ends_at = datetime.now(UTC) + timedelta(days=2, hours=1)
        await session.commit()

    assert await jobs.run_recorded("remind_trials_ending", jobs.remind_trials_ending, maker=SessionLocal) == (
        "Sent 1 reminders"
    )
    assert await jobs.run_recorded("remind_trials_ending", jobs.remind_trials_ending, maker=SessionLocal) == (
        "Sent 0 reminders"
    )
    inbox = (await client.get("/api/v1/notifications", headers=headers)).json()
    assert inbox["unread"] == 1
    assert inbox["items"][0]["title"] == "Your free trial ends in 3 days"
    assert sent == [("owner@example.com", "Your free trial ends in 3 days")]


async def test_ended_trial_tells_owner_and_billing_admins(client: AsyncClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    sent = capture_emails(monkeypatch)
    admin = await admin_headers(client)
    headers, business_id = await shop(client)
    await end_trial(business_id)

    assert (await client.get("/api/v1/branches", headers=headers)).status_code == 402
    # The bell still works for a blocked shop.
    inbox = (await client.get("/api/v1/notifications", headers=headers)).json()
    assert inbox["items"][0]["kind"] == "trial_ended"
    assert ("owner@example.com", "Your free trial has ended") in sent
    assert (await client.post("/api/v1/notifications/read-all", headers=headers)).status_code == 204

    kinds = [
        n["kind"] for n in (await client.get("/api/v1/admin/notifications", headers=admin)).json()["items"]
    ]
    assert "trial_ended" in kinds


async def test_announcement_reaches_owners_of_active_shops(client: AsyncClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    sent = capture_emails(monkeypatch)
    headers, _ = await shop(client)
    admin = await admin_headers(client)

    response = await client.post(
        "/api/v1/admin/announcements",
        json={
            "title": "New: label printing",
            "body": "Print shelf labels from Products.",
            "link": "/dashboard",
            "email": True,
        },
        headers=admin,
    )
    assert response.status_code == 201, response.text
    assert response.json()["recipients"] == 1
    assert sent == [("owner@example.com", "New: label printing")]

    inbox = (await client.get("/api/v1/notifications", headers=headers)).json()
    assert inbox["items"][0]["title"] == "New: label printing"
    history = (await client.get("/api/v1/admin/announcements", headers=admin)).json()["items"]
    assert history[0]["recipients"] == 1


async def test_billing_admin_cannot_send_announcements(client: AsyncClient) -> None:
    await admin_headers(client)
    await add_admin("billing@example.com", "billing")
    billing = auth(await login_token(client, "billing@example.com", "member-pass-123"))
    response = await client.post(
        "/api/v1/admin/announcements", json={"title": "Hello", "body": "Hello all"}, headers=billing
    )
    assert response.status_code == 403


async def test_users_only_see_their_own_notifications(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    other = await admin_headers_other(client)
    headers, _ = await shop(client)  # makes a "new shop" notification for each admin
    admin_item = (await client.get("/api/v1/admin/notifications", headers=admin)).json()["items"][0]
    assert (
        await client.post(f"/api/v1/notifications/{admin_item['id']}/read", headers=headers)
    ).status_code == 404
    assert (
        await client.post(f"/api/v1/admin/notifications/{admin_item['id']}/read", headers=other)
    ).status_code == 404


async def admin_headers_other(client: AsyncClient) -> dict[str, str]:
    await add_admin("second@example.com", "super_admin")
    return auth(await login_token(client, "second@example.com", "member-pass-123"))


async def test_announcement_link_stays_inside_the_app(client: AsyncClient) -> None:
    from tests.test_admin import admin_headers

    admin = await admin_headers(client)
    for bad in ["//evil.com/login", "/\\evil.com", "https://evil.com"]:
        response = await client.post(
            "/api/v1/admin/announcements", json={"title": "Hi", "body": "Hello", "link": bad}, headers=admin
        )
        assert response.status_code == 422, bad
