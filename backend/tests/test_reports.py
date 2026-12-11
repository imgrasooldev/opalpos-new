import uuid
from datetime import UTC, datetime

from httpx import AsyncClient
from sqlalchemy import select

from app.core.database import SessionLocal
from app.modules.billing import history, reports
from app.modules.billing.models import SubscriptionEvent, SubscriptionStatus
from app.modules.business.models import Business
from app.modules.monitoring import jobs
from tests.test_admin import admin_headers
from tests.test_admin_security import add_admin, auth, login_token
from tests.test_plans import end_trial, shop

REPORTS = "/api/v1/admin/reports"


async def plan_ids(client: AsyncClient, headers: dict[str, str]) -> dict[str, str]:
    plans = (await client.get("/api/v1/admin/plans", headers=headers)).json()
    return {p["code"]: p["id"] for p in plans}


async def test_mrr_moves_through_trial_upgrade_and_churn(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    _, business_id = await shop(client)
    plans = await plan_ids(client, admin)
    subscription = f"/api/v1/admin/businesses/{business_id}/subscription"

    # Trial -> paying on Growth ($59), then upgrade to Pro ($99), then suspended.
    assert (await client.patch(subscription, json={"status": "active"}, headers=admin)).status_code == 200
    assert (
        await client.patch(subscription, json={"plan_id": plans["pro"]}, headers=admin)
    ).status_code == 200
    report = (await client.get(REPORTS, headers=admin)).json()
    month = report["months"][-1]
    assert month["signups"] == 1
    assert month["conversions"] == 1
    assert month["new_cents"] == 5900
    assert month["expansion_cents"] == 4000
    assert month["mrr_end_cents"] == 9900
    assert report["summary"]["mrr_cents"] == 9900
    assert report["summary"]["arr_cents"] == 9900 * 12
    assert report["summary"]["paying_shops"] == 1
    assert report["summary"]["arpa_cents"] == 9900
    assert {p["name"]: p["mrr_cents"] for p in report["plans"]}["Pro"] == 9900

    suspend = await client.patch(
        f"/api/v1/admin/businesses/{business_id}", json={"is_active": False}, headers=admin
    )
    assert suspend.status_code == 200
    month = (await client.get(REPORTS, headers=admin)).json()["months"][-1]
    assert month["churned_cents"] == 9900
    assert month["churned_shops"] == 1
    assert month["mrr_end_cents"] == 0
    assert len((await client.get(REPORTS, params={"months": 6}, headers=admin)).json()["months"]) == 6

    resume = await client.patch(
        f"/api/v1/admin/businesses/{business_id}", json={"is_active": True}, headers=admin
    )
    assert resume.status_code == 200
    month = (await client.get(REPORTS, headers=admin)).json()["months"][-1]
    assert month["reactivation_cents"] == 9900
    assert month["mrr_end_cents"] == 9900


async def test_first_paid_plan_is_new_not_a_comeback(client: AsyncClient) -> None:
    _, business_id = await shop(client)
    async with SessionLocal() as session:
        business = await session.get(Business, uuid.UUID(business_id))
        assert business is not None
        plan_id = business.plan_id
        business.subscription_status = SubscriptionStatus.Active
        business.plan_id = None
        before = await history.snapshot(session, business)
        business.plan_id = plan_id
        await history.record(session, business, before)
        await session.commit()
        kinds = list(
            await session.scalars(
                select(SubscriptionEvent.kind).where(SubscriptionEvent.business_id == business.id)
            )
        )
    assert kinds[-1] == "new"


async def test_ended_trials_count_against_conversion(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    _, first = await shop(client)
    await end_trial(first)
    await jobs.run_recorded("expire_trials", jobs.expire_trials, maker=SessionLocal)
    month = (await client.get(REPORTS, headers=admin)).json()["months"][-1]
    assert month["trials_ended"] == 1
    assert month["conversions"] == 0
    assert month["conversion_rate"] == 0


async def test_months_replay_older_history() -> None:
    business = uuid.uuid4()
    async with SessionLocal() as session:
        session.add_all(
            [
                SubscriptionEvent(
                    business_id=business,
                    business_name="Old Shop",
                    kind="new",
                    status="active",
                    mrr_after_cents=2900,
                    created_at=datetime(2026, 10, 3, tzinfo=UTC),
                ),
                SubscriptionEvent(
                    business_id=business,
                    business_name="Old Shop",
                    kind="churned",
                    status="canceled",
                    mrr_before_cents=2900,
                    mrr_after_cents=0,
                    created_at=datetime(2026, 11, 20, tzinfo=UTC),
                ),
            ]
        )
        await session.commit()
        report = await reports.build_report(session, 3, now=datetime(2026, 12, 4, tzinfo=UTC))
    october, november, december = report.months
    assert (october.month, october.new_cents, october.mrr_end_cents) == ("2026-10", 2900, 2900)
    assert (november.mrr_start_cents, november.churned_cents, november.churn_rate) == (2900, 2900, 1.0)
    assert (december.mrr_start_cents, december.paying_start) == (0, 0)
    assert report.summary.last_month == "2026-11"
    csv = reports.months_csv(report)
    assert csv.splitlines()[0].startswith("Month,MRR start ($)")
    assert "2026-11,29.00,0.00,0.00,0.00,29.00" in csv


async def test_csv_export_and_who_may_see_reports(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    await shop(client)

    shops = await client.get(f"{REPORTS}/export", params={"kind": "shops"}, headers=admin)
    assert shops.status_code == 200
    assert shops.headers["content-type"].startswith("text/csv")
    assert "attachment" in shops.headers["content-disposition"]
    assert "Shop,Owner email,Plan,Status" in shops.text
    assert "Growth,trialing" in shops.text
    months = await client.get(f"{REPORTS}/export", headers=admin)
    assert months.text.startswith("Month,")

    support = await add_admin("support@example.com", "support")
    token = await login_token(client, support["email"], support["password"])
    assert (await client.get(REPORTS, headers=auth(token))).status_code == 403
    billing = await add_admin("billing@example.com", "billing")
    token = await login_token(client, billing["email"], billing["password"])
    assert (await client.get(REPORTS, headers=auth(token))).status_code == 200


async def test_report_follows_a_date_range(client: AsyncClient) -> None:
    from datetime import UTC, datetime

    from tests.test_admin import admin_headers

    headers = await admin_headers(client)
    today = datetime.now(UTC).date()
    start = today.replace(day=1).replace(month=1) if today.month > 2 else today.replace(day=1)
    body = (
        await client.get(
            "/api/v1/admin/reports", params={"from": str(start), "to": str(today)}, headers=headers
        )
    ).json()
    assert body["months"][0]["month"] == f"{start:%Y-%m}"
    assert body["months"][-1]["month"] == f"{today:%Y-%m}"
    too_long = await client.get(
        "/api/v1/admin/reports", params={"from": "2019-01-01", "to": str(today)}, headers=headers
    )
    assert too_long.json()["error"]["code"] == "range_too_long"
