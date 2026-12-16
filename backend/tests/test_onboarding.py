import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from app.core import mailer
from app.core.database import SessionLocal
from app.modules.business.models import Business
from tests.test_admin import admin_headers
from tests.test_plans import shop

URL = "/api/v1/admin/onboarding"


@pytest.fixture
def mails(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    sent: list[dict[str, str]] = []
    monkeypatch.setattr(
        mailer, "_send", lambda to, subject, body: sent.append({"to": to, "subject": subject, "body": body})
    )
    return sent


async def test_steps_funnel_stuck_and_reminder(client: AsyncClient, mails: list[dict[str, str]]) -> None:
    admin = await admin_headers(client)
    owner, business_id = await shop(client)

    fresh = (await client.get(f"/api/v1/admin/businesses/{business_id}/onboarding", headers=admin)).json()
    assert fresh["done"] == 0 and fresh["total"] == 9 and fresh["stuck"] is False
    assert fresh["next_step"] == "Add the shop's address"

    await client.patch(
        "/api/v1/business",
        json={"address_line1": "1200 Congress Ave", "city": "Austin", "state": "TX", "postal_code": "78701"},
        headers=owner,
    )
    tax = await client.post("/api/v1/taxes", json={"name": "Texas sales tax", "rate": "6.25"}, headers=owner)
    assert tax.status_code == 201

    now = (await client.get(f"/api/v1/admin/businesses/{business_id}/onboarding", headers=admin)).json()
    done = {s["key"] for s in now["steps"] if s["done"]}
    assert done == {"profile", "tax"} and now["percent"] == 22
    assert now["next_step"] == "Add a logo for receipts"

    # Signed up 5 days ago and not done: stuck.
    async with SessionLocal() as session:
        business = await session.get(Business, uuid.UUID(business_id))
        assert business is not None
        business.created_at = datetime.now(UTC) - timedelta(days=5)
        await session.commit()
    page = (await client.get(URL, params={"show": "stuck"}, headers=admin)).json()
    assert page["counts"]["stuck"] == 1 and page["items"][0]["id"] == business_id
    tax_step = next(f for f in page["funnel"] if f["key"] == "tax")
    assert tax_step["shops"] == 1 and tax_step["percent"] == 100

    sent = await client.post(f"/api/v1/admin/businesses/{business_id}/onboarding/remind", headers=admin)
    assert sent.status_code == 200, sent.text
    reminder = [m for m in mails if "left to finish setting up" in m["subject"]]
    assert len(reminder) == 1 and "7 steps left" in reminder[0]["body"]
    assert "Set up sales tax" not in reminder[0]["body"]
    again = await client.post(f"/api/v1/admin/businesses/{business_id}/onboarding/remind", headers=admin)
    assert again.status_code == 429
