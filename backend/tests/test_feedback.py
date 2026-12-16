"""What's new notes and the NPS survey."""

import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import update

from app.core.database import SessionLocal
from app.modules.auth.models import Role
from app.modules.business.models import Business
from app.modules.feedback.models import NpsResponse
from app.modules.feedback.service import nps_of
from tests.test_admin import admin_headers
from tests.test_business import add_user, bearer
from tests.test_plans import shop

API = "/api/v1"


async def test_whats_new_notes_and_the_dot(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, _ = await shop(client)
    assert (await client.get(f"{API}/whats-new", headers=owner)).json() == {"items": [], "unread": 0}

    bad = await client.post(
        f"{API}/admin/changelog",
        headers=admin,
        json={"title": "Gift cards", "body": "Sell gift cards.", "link": "javascript:alert(1)"},
    )
    assert bad.status_code == 422
    draft = await client.post(
        f"{API}/admin/changelog",
        headers=admin,
        json={"title": "Gift cards", "body": "Sell and redeem gift cards.", "tag": "new", "link": "/items"},
    )
    assert draft.status_code == 201 and draft.json()["published_at"] is None
    assert (await client.get(f"{API}/whats-new", headers=owner)).json()["items"] == []

    entry = draft.json()
    live = await client.put(
        f"{API}/admin/changelog/{entry['id']}",
        headers=admin,
        json={"title": "Gift cards", "body": "Sell and redeem gift cards.", "tag": "new", "published": True},
    )
    assert live.json()["published_at"] is not None
    news = (await client.get(f"{API}/whats-new", headers=owner)).json()
    assert news["unread"] == 1 and news["items"][0]["title"] == "Gift cards"

    assert (await client.post(f"{API}/whats-new/seen", headers=owner)).status_code == 204
    assert (await client.get(f"{API}/whats-new", headers=owner)).json()["unread"] == 0

    assert (await client.delete(f"{API}/admin/changelog/{entry['id']}", headers=admin)).status_code == 204
    assert (await client.get(f"{API}/admin/changelog", headers=admin)).json() == []
    log = (await client.get(f"{API}/admin/audit-log", headers=admin)).json()
    assert {"drafted_note", "published_note", "deleted_note"} <= {e["action"] for e in log["items"]}


async def _age(business_id: str, days: int) -> None:
    async with SessionLocal() as session:
        await session.execute(
            update(Business)
            .where(Business.id == uuid.UUID(business_id))
            .values(created_at=datetime.now(UTC) - timedelta(days=days))
        )
        await session.commit()


async def test_nps_asks_owners_after_30_days_then_every_90(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await shop(client)
    assert (await client.get(f"{API}/nps", headers=owner)).json() == {"ask": False}  # too new
    await _age(business_id, 31)
    assert (await client.get(f"{API}/nps", headers=owner)).json() == {"ask": True}

    # "Not now" waits 14 days.
    await client.post(f"{API}/nps", headers=owner, json={"score": None})
    assert (await client.get(f"{API}/nps", headers=owner)).json() == {"ask": False}
    async with SessionLocal() as session:
        await session.execute(update(NpsResponse).values(created_at=datetime.now(UTC) - timedelta(days=15)))
        await session.commit()
    assert (await client.get(f"{API}/nps", headers=owner)).json() == {"ask": True}

    bad = await client.post(f"{API}/nps", headers=owner, json={"score": 11})
    assert bad.status_code == 422
    sent = await client.post(f"{API}/nps", headers=owner, json={"score": 4, "comment": "Reports are slow"})
    assert sent.status_code == 204
    assert (await client.get(f"{API}/nps", headers=owner)).json() == {"ask": False}
    bell = (await client.get(f"{API}/admin/notifications", headers=admin)).json()
    assert any("Low survey score (4/10)" in n["title"] for n in bell["items"])

    page = (await client.get(f"{API}/admin/nps", headers=admin)).json()
    assert (
        page["responses"] == 1 and page["detractors"] == 1 and page["nps"] == -100 and page["dismissed"] == 1
    )
    assert page["items"][0]["comment"] == "Reports are slow" and page["items"][0]["shop"] == "Test Mart"
    assert len(page["months"]) == 6 and page["months"][-1]["responses"] == 1
    only = (await client.get(f"{API}/admin/nps", headers=admin, params={"group": "promoters"})).json()
    assert only["total"] == 0

    # Cashiers are never asked; turning it off stops it for everyone.
    cashier = await add_user(client, {"access_token": owner["Authorization"].split()[1]}, Role.Cashier)
    assert (await client.get(f"{API}/nps", headers=bearer(cashier))).json() == {"ask": False}
    off = await client.put(
        f"{API}/admin/nps/settings",
        headers=admin,
        json={"enabled": False, "first_after_days": 30, "every_days": 90, "snooze_days": 14},
    )
    assert off.status_code == 200


def test_nps_score() -> None:
    assert nps_of([]) is None
    assert nps_of([10, 9, 8, 7, 3]) == 20
    assert nps_of([10, 10]) == 100
