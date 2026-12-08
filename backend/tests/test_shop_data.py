import io
import uuid
import zipfile
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import func, select, update

from app.core.database import SessionLocal
from app.modules.auth.models import User
from app.modules.billing.models import Invoice
from app.modules.business.models import Business
from app.modules.support.models import Ticket
from tests.test_admin import admin_headers
from tests.test_admin_security import add_admin, auth, login_token
from tests.test_invoices import BILLING, paying_shop
from tests.test_plans import end_trial
from tests.test_support import A, open_ticket


def unzip(content: bytes) -> dict[str, str]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        return {name: archive.read(name).decode() for name in archive.namelist()}


async def test_owner_and_admin_download_shop_data(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await paying_shop(client, admin)
    ticket = await open_ticket(client, owner, subject="Drawer will not open")
    await client.post(
        f"{A}/{ticket['id']}/messages", headers=admin, json={"body": "Secret note", "internal": True}
    )
    await client.post(
        f"{BILLING}/invoices", headers=admin, json={"business_id": business_id, "amount_cents": 1250}
    )

    response = await client.get("/api/v1/business/export", headers=owner)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    assert "opalpos-test-mart-" in response.headers["content-disposition"]
    files = unzip(response.content)
    assert set(files) >= {"README.txt", "business.csv", "users.csv", "tickets.csv", "invoices.csv"}
    assert "Owner One" in files["users.csv"] and "password" not in files["users.csv"].lower()
    assert "Drawer will not open" in files["tickets.csv"]
    assert "12.50" in files["invoices.csv"]
    assert "Secret note" not in files["ticket_messages.csv"]  # internal notes stay internal

    admin_zip = await client.get(f"/api/v1/admin/businesses/{business_id}/export", headers=admin)
    assert "Secret note" in unzip(admin_zip.content)["ticket_messages.csv"]

    # Still works after the trial / plan has ended (the rest of the shop is blocked).
    await end_trial(business_id)
    assert (await client.get("/api/v1/business/export", headers=owner)).status_code == 200


async def test_closing_shop_is_deleted_after_the_date(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await paying_shop(client, admin)
    await open_ticket(client, owner)
    await client.post(
        f"{BILLING}/invoices", headers=admin, json={"business_id": business_id, "amount_cents": 900}
    )

    await add_admin("helper@example.com", "support")
    support = auth(await login_token(client, "helper@example.com", "member-pass-123"))
    url = f"/api/v1/admin/businesses/{business_id}/deletion"
    assert (await client.post(url, headers=support, json={"days": 30})).status_code == 403

    scheduled = await client.post(url, headers=admin, json={"days": 30})
    assert scheduled.status_code == 200, scheduled.text
    assert scheduled.json()["delete_after"]
    inbox = (await client.get("/api/v1/notifications", headers=owner)).json()
    assert any("will be deleted on" in n["title"] for n in inbox["items"])
    assert (await client.delete(url, headers=admin)).json()["delete_after"] is None
    await client.post(url, headers=admin, json={"days": 1})

    from app.modules.monitoring import jobs

    run = jobs.run_recorded
    assert await run("delete_closed_shops", jobs.delete_closed_shops, maker=SessionLocal) == "Deleted 0 shops"
    async with SessionLocal() as session:
        await session.execute(
            update(Business)
            .where(Business.id == uuid.UUID(business_id))
            .values(delete_after=datetime.now(UTC) - timedelta(minutes=1))
        )
        await session.commit()
    assert await run("delete_closed_shops", jobs.delete_closed_shops, maker=SessionLocal) == "Deleted 1 shops"

    shop_id = uuid.UUID(business_id)
    async with SessionLocal() as session:
        assert await session.get(Business, shop_id) is None
        assert await session.scalar(select(func.count(User.id)).where(User.business_id == shop_id)) == 0
        assert await session.scalar(select(func.count(Ticket.id)).where(Ticket.business_id == shop_id)) == 0
        # The books keep the bill, with the shop's name.
        kept = await session.scalar(select(Invoice).where(Invoice.business_name == "Test Mart"))
        assert kept is not None
    audit = (await client.get("/api/v1/admin/audit-log", headers=admin)).json()
    assert any(e["action"] == "deleted_business" and e["admin_name"] == "OpalPOS" for e in audit["items"])
