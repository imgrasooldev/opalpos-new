"""SaaS admin operations on a business: edit, owner, password, sign-out, open as owner, delete."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import String, select
from sqlalchemy.orm import Mapped, mapped_column

from app.core.admin_temp import ADMIN_TEMP_KEY, delete_expired_admin_rows
from app.core.database import AdminTempMixin, Base, IdMixin, SessionLocal, TimestampMixin
from tests.test_admin import admin_headers
from tests.test_auth import REGISTER, register

API = "/api/v1/admin/businesses"


class TempNote(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """Stands in for future business data (products, sales...) in these tests."""

    __tablename__ = "test_temp_notes"

    text: Mapped[str] = mapped_column(String(50))


async def setup(client: AsyncClient) -> tuple[dict[str, str], str, dict[str, str]]:
    tokens = await register(client)
    headers = await admin_headers(client)
    business_id = (await client.get(API, headers=headers)).json()["items"][0]["id"]
    return headers, business_id, tokens


async def test_detail_and_edit_business(client: AsyncClient) -> None:
    headers, business_id, _ = await setup(client)

    detail = (await client.get(f"{API}/{business_id}", headers=headers)).json()
    assert detail["owner"]["username"] == "owner.one"
    assert len(detail["users"]) == 1
    assert detail["branches"][0]["name"] == "Main branch"
    assert detail["timezone"] == "America/New_York"

    edited = await client.patch(
        f"{API}/{business_id}",
        json={"name": "Cloud Nine Vapes", "timezone": "America/Chicago"},
        headers=headers,
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["name"] == "Cloud Nine Vapes"

    bad = await client.patch(f"{API}/{business_id}", json={"timezone": "Mars/Base"}, headers=headers)
    assert bad.status_code == 422

    activity = (await client.get(f"{API}/{business_id}/activity", headers=headers)).json()
    assert activity[0]["action"] == "edited_business"
    assert activity[0]["admin_name"] == "Platform Admin"


async def test_edit_owner_checks_duplicates(client: AsyncClient) -> None:
    headers, business_id, _ = await setup(client)
    await register(
        client,
        business_name="Corner Shop",
        owner_name="Second Owner",
        username="second",
        email="second@example.com",
        phone="2025550110",
    )

    taken = await client.patch(f"{API}/{business_id}/owner", json={"username": "second"}, headers=headers)
    assert taken.status_code == 409

    ok = await client.patch(
        f"{API}/{business_id}/owner", json={"name": "Jake Miller", "username": "Jake.Miller"}, headers=headers
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["owner"]["username"] == "jake.miller"


async def test_reset_password_signs_owner_out(client: AsyncClient) -> None:
    headers, business_id, tokens = await setup(client)

    reset = await client.post(
        f"{API}/{business_id}/owner/password", json={"password": "New-Pass-2026"}, headers=headers
    )
    assert reset.status_code == 204

    old = await client.post(
        "/api/v1/auth/login", json={"login": "owner.one", "password": REGISTER["password"]}
    )
    assert old.status_code == 401
    new = await client.post("/api/v1/auth/login", json={"login": "owner.one", "password": "New-Pass-2026"})
    assert new.status_code == 200
    refresh = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh.status_code == 401


async def test_sign_out_everyone(client: AsyncClient) -> None:
    headers, business_id, tokens = await setup(client)
    response = await client.post(f"{API}/{business_id}/sign-out", headers=headers)
    assert response.json()["sessions"] == 1
    refresh = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh.status_code == 401


async def test_open_as_owner(client: AsyncClient) -> None:
    headers, business_id, _ = await setup(client)

    opened = await client.post(f"{API}/{business_id}/open-as-owner", headers=headers)
    assert opened.status_code == 200, opened.text
    body = opened.json()
    assert body["expires_in"] == 30 * 60
    assert "refresh_token" not in body

    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["username"] == "owner.one"
    assert me.json()["admin_view"]["admin_name"] == "Platform Admin"
    assert me.json()["admin_view"]["temp_data_hours"] == 2

    activity = (await client.get(f"{API}/{business_id}/activity", headers=headers)).json()
    assert activity[0]["action"] == "opened_as_owner"

    # "Show more": one at a time, each page older than the last one shown.
    first = (await client.get(f"{API}/{business_id}/activity?limit=1", headers=headers)).json()
    assert [a["id"] for a in first] == [activity[0]["id"]]
    rest = (
        await client.get(
            f"{API}/{business_id}/activity", params={"before": first[0]["created_at"]}, headers=headers
        )
    ).json()
    assert [a["id"] for a in rest] == [a["id"] for a in activity[1:]]


async def test_normal_login_has_no_admin_view(client: AsyncClient) -> None:
    tokens = await register(client)
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.json()["admin_view"] is None


async def test_cannot_open_suspended_business(client: AsyncClient) -> None:
    headers, business_id, _ = await setup(client)
    await client.patch(f"{API}/{business_id}", json={"is_active": False}, headers=headers)
    response = await client.post(f"{API}/{business_id}/open-as-owner", headers=headers)
    assert response.status_code == 409


async def test_delete_business(client: AsyncClient) -> None:
    headers, business_id, _ = await setup(client)
    response = await client.delete(f"{API}/{business_id}", headers=headers)
    assert response.status_code == 204
    assert (await client.get(f"{API}/{business_id}", headers=headers)).status_code == 404
    assert (await client.get(API, headers=headers)).json()["total"] == 0
    login = await client.post(
        "/api/v1/auth/login", json={"login": "owner.one", "password": REGISTER["password"]}
    )
    assert login.status_code == 401


async def test_admin_rows_are_stamped_and_cleaned_up() -> None:
    async with SessionLocal() as session:
        session.add(TempNote(text="normal"))
        await session.flush()
        session.info[ADMIN_TEMP_KEY] = datetime.now(UTC) - timedelta(minutes=1)
        session.add(TempNote(text="admin, expired"))
        await session.flush()
        session.info[ADMIN_TEMP_KEY] = datetime.now(UTC) + timedelta(hours=24)
        session.add(TempNote(text="admin, still shown"))
        await session.commit()

    async with SessionLocal() as session:
        assert await delete_expired_admin_rows(session) == 1
        left = sorted((await session.scalars(select(TempNote.text))).all())
    assert left == ["admin, still shown", "normal"]


async def test_delete_test_data_now(client: AsyncClient) -> None:
    headers, business_id, tokens = await setup(client)
    owner = {"Authorization": f"Bearer {tokens['access_token']}"}
    real = await client.post("/api/v1/customers", json={"first_name": "Real"}, headers=owner)
    assert real.status_code == 201, real.text

    opened = (await client.post(f"{API}/{business_id}/open-as-owner", headers=headers)).json()
    as_admin = {"Authorization": f"Bearer {opened['access_token']}"}
    test = await client.post("/api/v1/customers", json={"first_name": "Test"}, headers=as_admin)
    assert test.status_code == 201, test.text

    count = (await client.get(f"{API}/{business_id}/test-data", headers=headers)).json()
    assert count == {"rows": 1, "hours": 2}

    deleted = await client.delete(f"{API}/{business_id}/test-data", headers=headers)
    assert deleted.json()["rows"] == 1
    assert (await client.get(f"{API}/{business_id}/test-data", headers=headers)).json()["rows"] == 0
    names = [c["name"] for c in (await client.get("/api/v1/customers", headers=owner)).json()["items"]]
    assert names == ["Real"]
    activity = (await client.get(f"{API}/{business_id}/activity", headers=headers)).json()
    assert activity[0]["action"] == "deleted_test_data"


async def test_business_list_sorts_on_the_server(client: AsyncClient) -> None:
    headers, _, _ = await setup(client)
    for name, user, phone in (
        ("Alpha Vapes", "alpha.one", "2025550201"),
        ("Zulu Smoke", "zulu.one", "2025550202"),
    ):
        await register(client, business_name=name, username=user, email=f"{user}@example.com", phone=phone)

    def names(body: dict[str, list[dict[str, str]]]) -> list[str]:
        return [row["name"] for row in body["items"]]

    up = (await client.get(API, params={"sort": "name"}, headers=headers)).json()
    down = (await client.get(API, params={"sort": "-name"}, headers=headers)).json()
    assert names(up) == ["Alpha Vapes", "Test Mart", "Zulu Smoke"]
    assert names(down) == list(reversed(names(up)))
    # An unknown column falls back to newest first instead of failing.
    assert (await client.get(API, params={"sort": "nope"}, headers=headers)).status_code == 200
    page = (await client.get(API, params={"sort": "name", "page_size": 2, "page": 2}, headers=headers)).json()
    assert (names(page), page["total"]) == (["Zulu Smoke"], 3)


async def test_dashboard_trends_follow_the_date_range(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    await register(client)
    today = datetime.now(UTC).date()
    for days, unit, buckets in ((7, "day", 7), (30, "day", 30), (90, "week", None), (365, "month", None)):
        start = today - timedelta(days=days - 1)
        response = await client.get(f"/api/v1/admin/trends?from={start}&to={today}", headers=headers)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["unit"] == unit
        if buckets:
            assert len(body["points"]) == buckets
        assert body["points"][0]["start"] == str(start)
        assert body["current"]["signups"] >= 1
    default = (await client.get("/api/v1/admin/trends", headers=headers)).json()
    assert len(default["points"]) == 30
    bad = await client.get(
        f"/api/v1/admin/trends?from={today}&to={today - timedelta(days=3)}", headers=headers
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "bad_range"
    long = await client.get(
        f"/api/v1/admin/trends?from={today - timedelta(days=900)}&to={today}", headers=headers
    )
    assert long.json()["error"]["code"] == "range_too_long"


async def test_admin_saves_own_dashboard_layout(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    url = "/api/v1/admin/dashboard-layout"
    assert (await client.get(url, headers=headers)).json() == {"widgets": None}
    layout = {
        "widgets": [
            {"id": "signups", "size": "full", "hidden": False},
            {"id": "plans", "size": "third", "hidden": True},
        ]
    }
    assert (await client.put(url, headers=headers, json=layout)).status_code == 200
    assert (await client.get(url, headers=headers)).json() == layout
    assert (
        await client.put(url, headers=headers, json={"widgets": [{"id": "Bad Id!", "size": "full"}]})
    ).status_code == 422
    await client.put(url, headers=headers, json={"widgets": None})
    assert (await client.get(url, headers=headers)).json() == {"widgets": None}


async def test_business_list_filters_by_joined_date(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    await register(client)
    today = datetime.now(UTC).date()
    url = "/api/v1/admin/businesses"
    now = (
        await client.get(
            url, params={"from": str(today - timedelta(days=1)), "to": str(today)}, headers=headers
        )
    ).json()
    assert now["total"] >= 1
    old = (await client.get(url, params={"from": "2020-01-01", "to": "2020-12-31"}, headers=headers)).json()
    assert old["total"] == 0
    bad = await client.get(
        url, params={"from": str(today), "to": str(today - timedelta(days=2))}, headers=headers
    )
    assert bad.status_code == 422
