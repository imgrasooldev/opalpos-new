from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select

from app.core import monitoring
from app.core.database import SessionLocal
from app.main import app
from app.modules.auth.deps import CurrentUser
from app.modules.monitoring import jobs
from app.modules.monitoring.models import ErrorEvent, JobRun
from tests.test_admin import admin_headers
from tests.test_admin_security import add_admin, auth, login_token
from tests.test_auth import register

BOOM_PATH = "/api/v1/test-boom"


async def boom(user: CurrentUser) -> None:
    raise RuntimeError("Register drawer is broken")


def with_boom_route() -> None:
    if not any(getattr(r, "path", None) == BOOM_PATH for r in app.router.routes):
        app.add_api_route(BOOM_PATH, boom, methods=["GET"])


async def test_server_errors_are_saved_grouped_and_can_be_marked_fixed(client: AsyncClient) -> None:
    with_boom_route()
    shop = await register(client)
    shop_auth = {"Authorization": f"Bearer {shop['access_token']}"}

    for _ in range(2):
        response = await client.get(BOOM_PATH, headers=shop_auth)
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "server_error"
        assert response.json()["error"]["id"]

    headers = await admin_headers(client)
    groups = (await client.get("/api/v1/admin/monitoring/errors", headers=headers)).json()
    assert len(groups) == 1
    group = groups[0]
    assert group["error_type"] == "RuntimeError"
    assert group["route"] == BOOM_PATH
    assert group["count"] == 2
    assert group["shops_affected"] == 1

    detail = (
        await client.get(f"/api/v1/admin/monitoring/errors/{group['fingerprint']}", headers=headers)
    ).json()
    assert "Register drawer is broken" in detail["traceback"]
    assert detail["occurrences"][0]["business_name"]

    overview = (await client.get("/api/v1/admin/monitoring", headers=headers)).json()
    assert overview["errors_24h"] == 2
    assert overview["open_error_groups"] == 1

    fixed = await client.post(
        f"/api/v1/admin/monitoring/errors/{group['fingerprint']}/fixed", headers=headers
    )
    assert fixed.status_code == 204
    assert (await client.get("/api/v1/admin/monitoring/errors", headers=headers)).json() == []
    shown = (await client.get("/api/v1/admin/monitoring/errors?include_fixed=true", headers=headers)).json()
    assert shown[0]["fixed"] is True

    # It happens again: it is back on the list.
    await client.get(BOOM_PATH, headers=shop_auth)
    again = (await client.get("/api/v1/admin/monitoring/errors", headers=headers)).json()
    assert again[0]["count"] == 3
    assert again[0]["fixed"] is False


async def test_overview_shows_checks_jobs_and_shop_activity(client: AsyncClient) -> None:
    await register(client)
    headers = await admin_headers(client)

    body = (await client.get("/api/v1/admin/monitoring", headers=headers)).json()
    checks = {c["key"]: c for c in body["checks"]}
    assert checks["database"]["status"] == "ok"
    assert checks["worker"]["status"] == "down"  # no heartbeat yet
    assert {j["name"] for j in body["jobs"]} == set(jobs.JOBS)
    assert body["status"] == "down"
    assert body["shops"]["shops_active_24h"] == 1
    assert body["traffic"]["requests_1h"] >= 1  # register + admin login
    assert len(body["traffic"]["minutes"]) == 60

    await jobs.run_recorded("heartbeat", jobs.heartbeat, maker=SessionLocal)
    body = (await client.get("/api/v1/admin/monitoring", headers=headers)).json()
    checks = {c["key"]: c for c in body["checks"]}
    assert checks["worker"]["status"] == "ok"
    beat = next(j for j in body["jobs"] if j["name"] == "heartbeat")
    assert beat["status"] == "ok"
    assert beat["runs"] == 1


async def test_failed_job_is_recorded(client: AsyncClient) -> None:
    async def broken(_session: object) -> None:
        raise ValueError("disk full")

    try:
        await jobs.run_recorded("delete_old_errors", broken, maker=SessionLocal)
    except ValueError:
        pass
    async with SessionLocal() as session:
        row = await session.get(JobRun, "delete_old_errors")
        assert row is not None
        assert row.last_ok is False
        assert row.failures == 1
        assert "disk full" in (row.last_detail or "")


async def test_old_errors_are_deleted(client: AsyncClient) -> None:
    async with SessionLocal() as session:
        for days in (40, 1):
            session.add(
                ErrorEvent(
                    created_at=datetime.now(UTC) - timedelta(days=days),
                    fingerprint="0" * 16,
                    method="GET",
                    route="/x",
                    path="/x",
                    error_type="RuntimeError",
                    message="x",
                    traceback="x",
                )
            )
        await session.commit()
    await jobs.run_recorded("delete_old_errors", jobs.delete_old_errors, maker=SessionLocal)
    async with SessionLocal() as session:
        assert len(list(await session.scalars(select(ErrorEvent)))) == 1


async def test_billing_admin_sees_health_but_not_error_details(client: AsyncClient) -> None:
    await admin_headers(client)
    await add_admin("billing@example.com", "billing")
    token = await login_token(client, "billing@example.com", "member-pass-123")
    assert (await client.get("/api/v1/admin/monitoring", headers=auth(token))).status_code == 200
    assert (await client.get("/api/v1/admin/monitoring/errors", headers=auth(token))).status_code == 403


def test_request_stats_keep_one_hour() -> None:
    stats = monitoring.RequestStats()
    stats.add(10, 200, now=0)
    stats.add(30, 500, now=30)
    stats.add(20, 200, now=60 * 61)
    hour = stats.last_hour(now=60 * 61)
    assert sum(b.requests for _, b in hour) == 1
    assert 0 not in stats.buckets
