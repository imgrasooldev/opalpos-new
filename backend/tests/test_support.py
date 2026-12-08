from httpx import AsyncClient

from tests.test_admin import admin_headers
from tests.test_admin_security import add_admin, auth, login_token
from tests.test_notifications import capture_emails
from tests.test_plans import end_trial, shop

T = "/api/v1/support/tickets"
A = "/api/v1/admin/tickets"


async def open_ticket(
    client: AsyncClient, headers: dict[str, str], subject: str = "Printer not working"
) -> dict:  # type: ignore[type-arg]
    response = await client.post(
        T,
        json={"subject": subject, "category": "problem", "body": "The receipt printer prints blank pages."},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


async def test_full_conversation(client: AsyncClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    sent = capture_emails(monkeypatch)
    admin = await admin_headers(client)
    headers, _ = await shop(client)

    ticket = await open_ticket(client, headers)
    assert ticket["number"] == 1001
    assert ticket["status"] == "open"
    assert len(ticket["thread"]) == 1
    second = await open_ticket(client, headers, "Add a new user")
    assert second["number"] == 1002

    bell = (await client.get("/api/v1/admin/notifications", headers=admin)).json()
    assert any(n["kind"] == "ticket_new" and "#1001" in n["title"] for n in bell["items"])

    page = (await client.get(f"{A}?status=open", headers=admin)).json()
    assert page["total"] == 2
    assert page["counts"] == {"open": 2, "waiting": 0, "closed": 0, "overdue": 0}
    assert page["items"][0]["business_name"]

    # A private note never reaches the shop.
    note = await client.post(
        f"{A}/{ticket['id']}/messages", json={"body": "Known driver bug", "internal": True}, headers=admin
    )
    assert note.json()["status"] == "open"
    answer = await client.post(
        f"{A}/{ticket['id']}/messages", json={"body": "Please update the printer driver."}, headers=admin
    )
    body = answer.json()
    assert body["status"] == "waiting"
    assert body["assigned_admin_name"] == "Platform Admin"
    assert len(body["thread"]) == 3

    mine = (await client.get(f"{T}/{ticket['id']}", headers=headers)).json()
    assert [m["body"] for m in mine["thread"]] == [
        "The receipt printer prints blank pages.",
        "Please update the printer driver.",
    ]
    assert mine["business_name"] is None
    shop_bell = (await client.get("/api/v1/notifications", headers=headers)).json()
    assert shop_bell["items"][0]["title"] == "OpalPOS support replied to #1001"
    assert ("owner@example.com", "OpalPOS support replied to #1001") in sent

    # Shop answers: back to open, the assigned admin hears about it.
    back = await client.post(
        f"{T}/{ticket['id']}/messages", json={"body": "Done, it works now. Thanks!"}, headers=headers
    )
    assert back.json()["status"] == "open"
    bell = (await client.get("/api/v1/admin/notifications", headers=admin)).json()
    assert bell["items"][0]["kind"] == "ticket_reply"

    closed = await client.patch(
        f"{A}/{ticket['id']}", json={"status": "closed", "priority": "low"}, headers=admin
    )
    assert closed.json()["status"] == "closed"
    assert closed.json()["closed_at"]
    listed = (await client.get(T, headers=headers)).json()
    assert {t["status"] for t in listed} == {"closed", "open"}


async def test_shops_only_see_their_own_tickets(client: AsyncClient) -> None:
    headers, _ = await shop(client)
    ticket = await open_ticket(client, headers)
    other = await client.post(
        "/api/v1/auth/register",
        json={
            "business_name": "Other Shop",
            "owner_name": "Riley Park",
            "username": "riley.park",
            "email": "riley@example.com",
            "password": "other-pass-123",
        },
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert (await client.get(f"{T}/{ticket['id']}", headers=other_headers)).status_code == 404
    assert (await client.get(T, headers=other_headers)).json() == []


async def test_blocked_shop_can_still_ask_for_help(client: AsyncClient) -> None:
    headers, business_id = await shop(client)
    await end_trial(business_id)
    assert (await client.get("/api/v1/branches", headers=headers)).status_code == 402
    await open_ticket(client, headers, "Trial ended, how do I pay?")


async def test_assigning_tells_the_admin(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    await add_admin("support@example.com", "support")
    support = auth(await login_token(client, "support@example.com", "member-pass-123"))
    headers, _ = await shop(client)
    ticket = await open_ticket(client, headers)

    people = (await client.get(f"{A}/assignees", headers=admin)).json()
    sam = next(p for p in people if p["role"] == "support")
    assigned = await client.patch(f"{A}/{ticket['id']}", json={"assigned_admin_id": sam["id"]}, headers=admin)
    assert assigned.json()["assigned_admin_name"] == "Team Member"

    bell = (await client.get("/api/v1/admin/notifications", headers=support)).json()
    assert bell["items"][0]["kind"] == "ticket_assigned"
    mine = (await client.get(f"{A}?mine=true", headers=support)).json()
    assert mine["total"] == 1
    search = (await client.get(f"{A}?search=%23{ticket['number']}", headers=admin)).json()
    assert search["total"] == 1
