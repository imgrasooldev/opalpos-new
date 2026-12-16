"""Privacy requests (CCPA): a customer's data download and deletion, admin-logged requests, retention."""

from datetime import UTC, date, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import update

from app.core.database import SessionLocal
from app.modules.auth.models import Role
from app.modules.privacy.models import DataRequest
from app.modules.privacy.service import daily, mask_person
from tests.test_admin import admin_headers
from tests.test_auth import register
from tests.test_business import add_user, bearer

API = "/api/v1"


def test_masking() -> None:
    assert mask_person("Maria", "Lopez", "maria@gmail.com", None) == "M. L., m***@gmail.com"
    assert mask_person(None, None, None, "2125550123") == "***-0123"
    assert mask_person(None, None, None, None) == "Customer"


async def test_customer_download_and_delete(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    made = await client.post(
        f"{API}/customers",
        headers=h,
        json={"first_name": "Maria", "last_name": "Lopez", "email": "maria@gmail.com", "phone": "2125550123"},
    )
    customer = made.json()

    cashier = await add_user(client, owner, Role.Cashier)
    no = await client.get(f"{API}/customers/{customer['id']}/privacy-export", headers=bearer(cashier))
    assert no.status_code == 403

    export = await client.get(f"{API}/customers/{customer['id']}/privacy-export", headers=h)
    assert export.status_code == 200 and "attachment" in export.headers["content-disposition"]
    body = export.json()
    assert body["customer"]["email"] == "maria@gmail.com" and body["shop"] == "Test Mart"

    gone = await client.post(f"{API}/customers/{customer['id']}/privacy-delete", headers=h)
    assert gone.status_code == 204
    assert (await client.get(f"{API}/customers/{customer['id']}", headers=h)).status_code == 404

    log = (await client.get(f"{API}/privacy-requests", headers=h)).json()
    assert [r["kind"] for r in log] == ["delete", "access"] or [r["kind"] for r in log] == [
        "access",
        "delete",
    ]
    assert all(r["subject"] == "M. L., m***@gmail.com" and r["status"] == "done" for r in log)
    assert "maria" not in str(log).lower()

    admin = await admin_headers(client)
    page = (await client.get(f"{API}/admin/privacy", headers=admin)).json()
    assert page["counts"]["done"] == 2 and page["items"][0]["shop_name"] == "Test Mart"


async def test_admin_logged_request_due_in_45_days(client: AsyncClient) -> None:
    await register(client)
    admin = await admin_headers(client)
    missing = await client.post(
        f"{API}/admin/privacy/requests",
        headers=admin,
        json={"kind": "delete", "subject": "x@y.com", "shop": "nope"},
    )
    assert missing.status_code == 422
    made = await client.post(
        f"{API}/admin/privacy/requests",
        headers=admin,
        json={
            "kind": "delete",
            "subject": "jane@example.com",
            "shop": "test mart",
            "note": "Emailed support",
        },
    )
    assert made.status_code == 201, made.text
    row = made.json()
    assert row["subject"] == "j***@example.com" and row["status"] == "open" and row["days_left"] in (44, 45)

    # Due soon / overdue: admins are reminded once.
    async with SessionLocal() as session:
        await session.execute(update(DataRequest).values(due_at=datetime.now(UTC) - timedelta(days=1)))
        await session.commit()
        assert "1 requests due" in await daily(session)
    page = (await client.get(f"{API}/admin/privacy", headers=admin, params={"show": "overdue"})).json()
    assert page["counts"]["overdue"] == 1 and page["items"][0]["overdue"]
    bell = (await client.get(f"{API}/admin/notifications", headers=admin)).json()
    assert any(n["title"].startswith("Overdue: privacy request") for n in bell["items"])

    denied = await client.post(
        f"{API}/admin/privacy/requests/{row['id']}", headers=admin, json={"action": "deny"}
    )
    assert denied.status_code == 422
    done = await client.post(
        f"{API}/admin/privacy/requests/{row['id']}", headers=admin, json={"action": "done", "note": "Deleted"}
    )
    assert done.json()["status"] == "done"
    again = await client.post(
        f"{API}/admin/privacy/requests/{row['id']}", headers=admin, json={"action": "done"}
    )
    assert again.status_code == 409

    future = await client.post(
        f"{API}/admin/privacy/requests",
        headers=admin,
        json={"kind": "access", "subject": "Sam", "received_on": str(date.today() + timedelta(days=5))},
    )
    assert future.status_code == 422


async def test_retention_settings(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    page = (await client.get(f"{API}/admin/privacy", headers=admin)).json()
    assert page["retention"]["login_history_days"] == 180
    assert {r["key"] for r in page["retention_rows"]} >= {"audit_log", "email_log_days", "data_requests"}
    bad = await client.put(f"{API}/admin/privacy/retention", headers=admin, json={"login_history_days": 5})
    assert bad.status_code == 422
    ok = await client.put(
        f"{API}/admin/privacy/retention", headers=admin, json={"login_history_days": 90, "email_log_days": 60}
    )
    assert ok.status_code == 200 and ok.json()["login_history_days"] == 90
    page = (await client.get(f"{API}/admin/privacy", headers=admin)).json()
    row = next(r for r in page["retention_rows"] if r["key"] == "login_history_days")
    assert row["keep"] == "90 days"
