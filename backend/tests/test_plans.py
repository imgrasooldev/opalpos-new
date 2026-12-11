import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient

from app.core.database import SessionLocal
from app.modules.business.models import Business
from app.modules.monitoring import jobs
from tests.test_admin import admin_headers
from tests.test_admin_security import add_admin, auth, login_token
from tests.test_auth import register


async def shop(client: AsyncClient, **overrides: str) -> tuple[dict[str, str], str]:
    tokens = await register(client, **overrides)
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    return headers, me["business_id"]


async def end_trial(business_id: str) -> None:
    async with SessionLocal() as session:
        business = await session.get(Business, uuid.UUID(business_id))
        assert business is not None
        business.trial_ends_at = datetime.now(UTC) - timedelta(minutes=1)
        await session.commit()


async def test_sign_up_starts_a_14_day_trial_on_growth(client: AsyncClient) -> None:
    headers, _ = await shop(client)
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["subscription"]["status"] == "trialing"
    assert me["subscription"]["plan_name"] == "Growth"
    assert me["subscription"]["days_left"] == 14
    assert me["subscription"]["blocked"] is False

    sub = (await client.get("/api/v1/subscription", headers=headers)).json()
    assert sub["plan"]["max_branches"] == 3
    assert sub["usage"]["branches"] == 1
    plans = (await client.get("/api/v1/subscription/plans", headers=headers)).json()
    assert [p["code"] for p in plans] == ["starter", "growth", "pro"]


async def test_branch_limit_comes_from_the_plan(client: AsyncClient) -> None:
    headers, _ = await shop(client)
    for name in ("Second", "Third"):
        assert (
            await client.post("/api/v1/branches", json={"name": name}, headers=headers)
        ).status_code == 201
    response = await client.post("/api/v1/branches", json={"name": "Fourth"}, headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "plan_limit"
    assert "Growth plan allows 3 branches" in response.json()["error"]["message"]


async def test_ended_trial_blocks_the_shop_but_not_the_plan_page(client: AsyncClient) -> None:
    headers, business_id = await shop(client)
    await end_trial(business_id)

    blocked = await client.get("/api/v1/branches", headers=headers)
    assert blocked.status_code == 402
    assert blocked.json()["error"]["code"] == "trial_ended"
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["subscription"]["status"] == "expired"
    assert me["subscription"]["blocked"] is True
    assert (await client.get("/api/v1/subscription", headers=headers)).status_code == 200
    assert (await client.get("/api/v1/subscription/plans", headers=headers)).status_code == 200


async def test_hourly_job_ends_trials(client: AsyncClient) -> None:
    _, business_id = await shop(client)
    await end_trial(business_id)
    assert (
        await jobs.run_recorded("expire_trials", jobs.expire_trials, maker=SessionLocal) == "Ended 1 trials"
    )


async def test_admin_extends_trial_changes_plan_and_activates(client: AsyncClient) -> None:
    headers, business_id = await shop(client)
    await end_trial(business_id)
    await client.get("/api/v1/auth/me", headers=headers)  # marks it expired
    admin = await admin_headers(client)

    plans = (await client.get("/api/v1/admin/plans", headers=admin)).json()
    starter = next(p for p in plans if p["code"] == "starter")
    growth = next(p for p in plans if p["code"] == "growth")
    assert growth["shops"] == 1

    later = (datetime.now(UTC) + timedelta(days=7)).isoformat()
    row = await client.patch(
        f"/api/v1/admin/businesses/{business_id}/subscription", json={"trial_ends_at": later}, headers=admin
    )
    assert row.status_code == 200, row.text
    assert row.json()["subscription_status"] == "trialing"
    assert (await client.get("/api/v1/branches", headers=headers)).status_code == 200

    row = await client.patch(
        f"/api/v1/admin/businesses/{business_id}/subscription",
        json={"plan_id": starter["id"], "status": "active"},
        headers=admin,
    )
    assert row.json()["plan_name"] == "Starter"
    assert row.json()["subscription_status"] == "active"

    stats = (await client.get("/api/v1/admin/stats", headers=admin)).json()
    assert stats["mrr_cents"] == 2900
    activity = (await client.get(f"/api/v1/admin/businesses/{business_id}/activity", headers=admin)).json()
    assert activity[0]["action"] == "changed_subscription"
    listed = (await client.get("/api/v1/admin/businesses?plan_status=active", headers=admin)).json()
    assert listed["total"] == 1

    # Starter allows 1 branch; the shop has 1.
    over = await client.post("/api/v1/branches", json={"name": "Second"}, headers=headers)
    assert over.status_code == 403


async def test_trialing_needs_a_future_end_date(client: AsyncClient) -> None:
    _, business_id = await shop(client)
    admin = await admin_headers(client)
    await client.patch(
        f"/api/v1/admin/businesses/{business_id}/subscription", json={"status": "active"}, headers=admin
    )
    await end_trial(business_id)
    back = await client.patch(
        f"/api/v1/admin/businesses/{business_id}/subscription", json={"status": "trialing"}, headers=admin
    )
    assert back.status_code == 422


async def test_plan_editing_roles(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    created = await client.post(
        "/api/v1/admin/plans",
        json={"code": "enterprise", "name": "Enterprise", "price_monthly_cents": 19900, "is_public": False},
        headers=admin,
    )
    assert created.status_code == 201, created.text
    plan_id = created.json()["id"]
    edited = await client.patch(f"/api/v1/admin/plans/{plan_id}", json={"max_branches": 50}, headers=admin)
    assert edited.json()["max_branches"] == 50

    await add_admin("support@example.com", "support")
    support = auth(await login_token(client, "support@example.com", "member-pass-123"))
    assert (
        await client.patch(f"/api/v1/admin/plans/{plan_id}", json={"name": "X"}, headers=support)
    ).status_code == 403
    await add_admin("billing@example.com", "billing")
    billing = auth(await login_token(client, "billing@example.com", "member-pass-123"))
    assert (
        await client.patch(f"/api/v1/admin/plans/{plan_id}", json={"name": "Big"}, headers=billing)
    ).status_code == 200


async def test_trial_count_is_as_of_now(client: AsyncClient) -> None:
    """Ended trials (before the hourly job runs) and paused shops are not counted as on trial."""
    from sqlalchemy import select

    from tests.test_admin import add_second_business

    await register(client)
    await add_second_business(client)
    await register(
        client,
        business_name="Paused Shop",
        owner_name="Third Owner",
        username="third",
        email="third@example.com",
        phone="2025550111",
    )
    admin = await admin_headers(client)
    stats = (await client.get("/api/v1/admin/stats", headers=admin)).json()
    assert stats["businesses_trialing"] == 3

    async with SessionLocal() as session:
        shops = {b.name: b for b in await session.scalars(select(Business))}
        shops["Corner Shop"].trial_ends_at = datetime.now(UTC) - timedelta(hours=1)  # job not run yet
        shops["Paused Shop"].is_active = False
        await session.commit()

    stats = (await client.get("/api/v1/admin/stats", headers=admin)).json()
    assert stats["businesses_trialing"] == 1
    assert stats["status_counts"]["trialing"] == 1
    assert stats["businesses_expired"] == 1
    listed = (await client.get("/api/v1/admin/businesses?plan_status=trialing", headers=admin)).json()
    names = {row["name"] for row in listed["items"]}
    assert "Corner Shop" not in names and "Test Mart" in names  # the ended trial is listed as expired
