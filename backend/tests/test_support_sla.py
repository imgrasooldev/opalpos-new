import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import update

from app.core.database import SessionLocal
from app.modules.support.models import Ticket
from tests.test_admin import admin_headers
from tests.test_admin_security import add_admin, auth, login_token
from tests.test_plans import shop
from tests.test_support import A, open_ticket

REPLIES = f"{A}/replies"


async def age(ticket_id: str, hours: int) -> None:
    async with SessionLocal() as session:
        await session.execute(
            update(Ticket)
            .where(Ticket.id == uuid.UUID(ticket_id))
            .values(last_message_at=datetime.now(UTC) - timedelta(hours=hours))
        )
        await session.commit()


async def test_open_tickets_show_reply_due_and_overdue(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, _ = await shop(client)
    fresh = await open_ticket(client, owner, subject="Fresh one")
    late = await open_ticket(client, owner, subject="Waiting too long")
    await age(late["id"], 30)  # normal priority: 24 hours

    page = (await client.get(A, headers=admin, params={"status": "open"})).json()
    assert page["counts"]["overdue"] == 1
    assert [t["subject"] for t in page["items"]] == ["Waiting too long", "Fresh one"]  # longest wait first
    assert page["items"][0]["overdue"] is True
    assert page["items"][1]["overdue"] is False and page["items"][1]["reply_due_at"]

    only_late = (await client.get(A, headers=admin, params={"status": "overdue"})).json()
    assert [t["id"] for t in only_late["items"]] == [late["id"]]

    # Urgent: 2 hours, so the fresh one becomes late after 3.
    await client.patch(f"{A}/{fresh['id']}", headers=admin, json={"priority": "urgent"})
    await age(fresh["id"], 3)
    assert (await client.get(A, headers=admin)).json()["counts"]["overdue"] == 2

    # Answering stops the clock; the shop never sees SLA fields.
    reply = await client.post(f"{A}/{late['id']}/messages", headers=admin, json={"body": "On it"})
    assert reply.json()["overdue"] is False and reply.json()["reply_due_at"] is None
    mine = (await client.get("/api/v1/support/tickets", headers=owner)).json()
    assert all(t["reply_due_at"] is None for t in mine)


async def test_canned_replies_for_support_team(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    made = await client.post(
        REPLIES,
        headers=admin,
        json={"title": "Printer reset", "body": "Hi {name}, please restart the printer."},
    )
    assert made.status_code == 201, made.text
    reply_id = made.json()["id"]
    edited = await client.patch(
        f"{REPLIES}/{reply_id}",
        headers=admin,
        json={"title": "Printer reset", "body": "Hi {name}, unplug it."},
    )
    assert edited.json()["body"] == "Hi {name}, unplug it."
    assert [r["title"] for r in (await client.get(REPLIES, headers=admin)).json()["items"]] == [
        "Printer reset"
    ]

    await add_admin("money@example.com", "billing")
    billing = auth(await login_token(client, "money@example.com", "member-pass-123"))
    assert (await client.get(REPLIES, headers=billing)).status_code == 200
    assert (
        await client.post(REPLIES, headers=billing, json={"title": "x y", "body": "x y"})
    ).status_code == 403

    assert (await client.delete(f"{REPLIES}/{reply_id}", headers=admin)).status_code == 204
    assert (await client.get(REPLIES, headers=admin)).json()["items"] == []
