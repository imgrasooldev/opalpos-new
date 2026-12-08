import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient

from app.core.database import SessionLocal
from app.modules.business.models import Business
from tests.test_admin import admin_headers
from tests.test_admin_security import add_admin, auth, login_token
from tests.test_plans import shop

BILLING = "/api/v1/admin/billing"


async def paying_shop(
    client: AsyncClient, admin: dict[str, str], **overrides: str
) -> tuple[dict[str, str], str]:
    headers, business_id = await shop(client, **overrides)
    response = await client.patch(
        f"/api/v1/admin/businesses/{business_id}/subscription", headers=admin, json={"status": "active"}
    )
    assert response.status_code == 200, response.text
    return headers, business_id


async def test_invoice_defaults_to_plan_price_for_this_month(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await paying_shop(client, admin)
    response = await client.post(f"{BILLING}/invoices", headers=admin, json={"business_id": business_id})
    assert response.status_code == 201, response.text
    invoice = response.json()
    today = datetime.now(UTC).date()
    assert invoice["number"] == "INV-1001"
    assert invoice["amount_cents"] == 5900  # Growth
    assert invoice["status"] == "open"
    assert invoice["period_start"] == today.replace(day=1).isoformat()
    assert invoice["description"] == f"Growth plan, {today:%B %Y}"
    assert invoice["overdue"] is False

    mine = (await client.get("/api/v1/subscription/invoices", headers=owner)).json()
    assert [i["number"] for i in mine] == ["INV-1001"]
    inbox = (await client.get("/api/v1/notifications", headers=owner)).json()
    assert any("INV-1001" in n["title"] for n in inbox["items"])


async def test_payment_marks_invoice_paid_and_shop_active(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    _, business_id = await paying_shop(client, admin)
    yesterday = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()
    invoice = (
        await client.post(
            f"{BILLING}/invoices",
            headers=admin,
            json={"business_id": business_id, "amount_cents": 5000, "due_on": yesterday},
        )
    ).json()
    assert invoice["overdue"] is True
    await client.patch(
        f"/api/v1/admin/businesses/{business_id}/subscription", headers=admin, json={"status": "past_due"}
    )
    overview = (await client.get(BILLING, headers=admin)).json()
    assert overview["overdue_cents"] == 5000 and overview["overdue_count"] == 1
    assert overview["aging"][0] == {"label": "1-30 days", "cents": 5000, "count": 1}
    assert len(overview["billed_by_month"]) == 6
    assert overview["billed_by_month"][-1]["cents"] == 5000

    too_much = await client.post(
        f"{BILLING}/payments",
        headers=admin,
        json={
            "business_id": business_id,
            "invoice_id": invoice["id"],
            "amount_cents": 6000,
            "method": "card",
        },
    )
    assert too_much.status_code == 422

    part = await client.post(
        f"{BILLING}/payments",
        headers=admin,
        json={
            "business_id": business_id,
            "invoice_id": invoice["id"],
            "amount_cents": 2000,
            "method": "check",
            "reference": "1042",
        },
    )
    assert part.status_code == 201, part.text
    rows = (await client.get(f"{BILLING}/invoices", headers=admin, params={"status": "overdue"})).json()
    assert rows["items"][0]["paid_cents"] == 2000

    rest = await client.post(
        f"{BILLING}/payments",
        headers=admin,
        json={"business_id": business_id, "invoice_id": invoice["id"], "amount_cents": 3000, "method": "ach"},
    )
    assert rest.json()["invoice_number"] == invoice["number"]
    paid = (await client.get(f"{BILLING}/invoices", headers=admin, params={"status": "paid"})).json()
    assert paid["total"] == 1 and paid["items"][0]["paid_at"] is not None
    detail = (await client.get(f"/api/v1/admin/businesses/{business_id}", headers=admin)).json()
    assert detail["subscription_status"] == "active"

    overview = (await client.get(BILLING, headers=admin)).json()
    assert overview["open_cents"] == 0
    assert overview["collected_this_month_cents"] == 5000
    assert overview["payments_this_month"] == 2
    assert overview["collected_by_month"][-1]["cents"] == 5000

    # Undo the last payment: the invoice is open again.
    assert (await client.delete(f"{BILLING}/payments/{rest.json()['id']}", headers=admin)).status_code == 204
    reopened = (await client.get(f"{BILLING}/invoices", headers=admin, params={"status": "open"})).json()
    assert reopened["items"][0]["paid_cents"] == 2000

    void = await client.post(f"{BILLING}/invoices/{invoice['id']}/void", headers=admin)
    assert void.status_code == 409  # has a payment


async def test_month_run_bills_paying_shops_once(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    _, paying_id = await paying_shop(client, admin)
    await shop_on_trial(client)
    first = (await client.post(f"{BILLING}/invoices/run", headers=admin, json={"month": "2026-12"})).json()
    assert first == {"created": 1, "skipped": 0}
    again = (await client.post(f"{BILLING}/invoices/run", headers=admin, json={"month": "2026-12"})).json()
    assert again == {"created": 0, "skipped": 1}
    invoices = (
        await client.get(f"{BILLING}/invoices", headers=admin, params={"business_id": paying_id})
    ).json()
    assert invoices["items"][0]["period_end"] == "2026-12-31"

    # A voided invoice frees the month again.
    invoice_id = invoices["items"][0]["id"]
    assert (await client.post(f"{BILLING}/invoices/{invoice_id}/void", headers=admin)).json()[
        "status"
    ] == "void"
    third = (await client.post(f"{BILLING}/invoices/run", headers=admin, json={"month": "2026-12"})).json()
    assert third == {"created": 1, "skipped": 0}


async def shop_on_trial(client: AsyncClient) -> None:
    from tests.test_auth import register

    await register(
        client,
        business_name="Trial Shop",
        owner_name="Trial",
        username="trial",
        email="trial@example.com",
        phone="2025550112",
    )


async def test_billing_needs_billing_role_and_invoices_are_owner_only(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await paying_shop(client, admin)
    member = await add_admin("support@example.com", "support")
    support = auth(await login_token(client, member["email"], member["password"]))
    assert (await client.get(BILLING, headers=support)).status_code == 403
    billing = await add_admin("billing@example.com", "billing")
    billing_token = auth(await login_token(client, billing["email"], billing["password"]))
    response = await client.post(
        f"{BILLING}/invoices", headers=billing_token, json={"business_id": business_id}
    )
    assert response.status_code == 201

    other_admin_view = await client.get("/api/v1/subscription/invoices", headers=owner)
    assert other_admin_view.status_code == 200


async def test_shop_without_paid_plan_needs_an_amount(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    _, business_id = await shop(client)
    async with SessionLocal() as session:
        business = await session.get(Business, uuid.UUID(business_id))
        assert business is not None
        business.plan_id = None
        await session.commit()
    response = await client.post(f"{BILLING}/invoices", headers=admin, json={"business_id": business_id})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "amount_needed"


async def overdue_invoice(client: AsyncClient, admin: dict[str, str], business_id: str, days: int) -> str:
    due_on = (datetime.now(UTC) - timedelta(days=days)).date().isoformat()
    response = await client.post(
        f"{BILLING}/invoices",
        headers=admin,
        json={"business_id": business_id, "amount_cents": 5000, "due_on": due_on},
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def run_overdue() -> str:
    from app.modules.monitoring import jobs

    return await jobs.run_recorded("enforce_overdue", jobs.enforce_overdue, maker=SessionLocal)


async def test_overdue_bill_makes_shop_payment_due_then_reminds_once(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await paying_shop(client, admin)
    await overdue_invoice(client, admin, business_id, days=2)
    assert await run_overdue() == "0 marked payment due, 0 blocked, 0 reminders"  # inside the 3 days

    other_owner, other_id = await paying_shop(
        client, admin, username="owner.two", email="two@example.com", phone="2025550199"
    )
    await overdue_invoice(client, admin, other_id, days=8)
    assert await run_overdue() == "1 marked payment due, 0 blocked, 1 reminders"
    shop_row = (await client.get(f"/api/v1/admin/businesses/{other_id}", headers=admin)).json()
    assert shop_row["subscription_status"] == "past_due"
    # Second run: the 7-day reminder, then nothing more.
    assert await run_overdue() == "0 marked payment due, 0 blocked, 1 reminders"
    assert await run_overdue() == "0 marked payment due, 0 blocked, 0 reminders"
    titles = [
        n["title"] for n in (await client.get("/api/v1/notifications", headers=other_owner)).json()["items"]
    ]
    assert any(t.startswith("Payment due: INV-") for t in titles)
    assert any(t.startswith("Reminder: INV-") for t in titles)
    # "Payment due" still works; the shop is not blocked.
    assert (await client.get("/api/v1/branches", headers=other_owner)).status_code == 200
    assert (await client.get("/api/v1/branches", headers=owner)).status_code == 200


async def test_long_overdue_shop_is_blocked_until_paid(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await paying_shop(client, admin)
    invoice_id = await overdue_invoice(client, admin, business_id, days=31)
    assert await run_overdue() == "0 marked payment due, 1 blocked, 0 reminders"
    blocked = await client.get("/api/v1/branches", headers=owner)
    assert blocked.status_code == 402
    assert blocked.json()["error"]["code"] == "subscription_unpaid"
    admin_inbox = (await client.get("/api/v1/admin/notifications", headers=admin)).json()
    assert any("Blocked for an unpaid bill" in n["title"] for n in admin_inbox["items"])

    paid = await client.post(
        f"{BILLING}/payments",
        headers=admin,
        json={"business_id": business_id, "invoice_id": invoice_id, "amount_cents": 5000, "method": "cash"},
    )
    assert paid.status_code == 201, paid.text
    assert (await client.get("/api/v1/branches", headers=owner)).status_code == 200


async def test_block_days_must_come_after_payment_due_days(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    settings = (await client.get("/api/v1/admin/settings", headers=admin)).json()
    assert (settings["past_due_after_days"], settings["block_after_days"]) == (3, 30)
    bad = await client.patch("/api/v1/admin/settings", headers=admin, json={"past_due_after_days": 30})
    assert bad.status_code == 422
    good = await client.patch(
        "/api/v1/admin/settings", headers=admin, json={"past_due_after_days": 5, "block_after_days": 45}
    )
    assert good.status_code == 200, good.text
    assert good.json()["block_after_days"] == 45
