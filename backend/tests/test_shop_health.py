import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import delete, select, update

from app.core.database import SessionLocal
from app.modules.admin.health import score_shop
from app.modules.auth.models import RefreshToken, User
from app.modules.business.models import Business
from tests.test_admin import admin_headers
from tests.test_plans import shop
from tests.test_support import open_ticket

HEALTH = "/api/v1/admin/shop-health"


def test_score_rewards_daily_use_and_flags_quiet_shops() -> None:
    now = datetime.now(UTC)
    busy = score_shop(
        now=now,
        created_at=now - timedelta(days=60),
        status="active",
        last_seen=now - timedelta(hours=2),
        active_days=14,
        users_active=3,
        users_total=3,
        open_tickets=0,
        overdue=False,
        trial_ends_at=None,
    )
    assert busy == (100, "healthy", [])

    quiet = score_shop(
        now=now,
        created_at=now - timedelta(days=60),
        status="past_due",
        last_seen=now - timedelta(days=20),
        active_days=0,
        users_active=0,
        users_total=1,
        open_tickets=1,
        overdue=True,
        trial_ends_at=None,
    )
    assert quiet[0] == 0 and quiet[1] == "high"
    assert quiet[2] == [
        "No use for 20 days",
        "Used on only 0 of the last 14 days",
        "Only the owner has an account",
        "Bill overdue",
        "1 open support ticket",
    ]


async def test_quiet_shops_come_first_with_reasons(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, active_id = await shop(client)
    await open_ticket(client, owner)
    _, quiet_id = await shop(client, username="quiet.one", email="quiet@example.com", phone="2025550188")
    async with SessionLocal() as session:
        await session.execute(
            update(Business)
            .where(Business.id == uuid.UUID(quiet_id))
            .values(created_at=datetime.now(UTC) - timedelta(days=30))
        )
        users = select(User.id).where(User.business_id == uuid.UUID(quiet_id))
        await session.execute(delete(RefreshToken).where(RefreshToken.user_id.in_(users)))
        await session.commit()

    page = (await client.get(HEALTH, headers=admin)).json()
    first, second = page["items"]
    assert first["id"] == quiet_id
    assert first["level"] == "high" and first["score"] == 0
    assert first["reasons"][0] == "Never used after sign-up"
    assert second["id"] == active_id
    assert second["active_days"] == 1 and second["users_active"] == 1
    assert "1 open support ticket" in second["reasons"]
    assert page["counts"]["high"] == 1

    only_high = (await client.get(HEALTH, headers=admin, params={"level": "high"})).json()
    assert [h["id"] for h in only_high["items"]] == [quiet_id]
