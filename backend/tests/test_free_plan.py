"""A shop on a $0 plan keeps running when its free trial ends."""

from httpx import AsyncClient

from app.core.database import SessionLocal
from app.modules.monitoring import jobs
from tests.test_admin import admin_headers
from tests.test_plans import end_trial, shop

BUSINESSES = "/api/v1/admin/businesses"


async def _free_shop(client: AsyncClient) -> tuple[dict[str, str], dict[str, str], str]:
    admin = await admin_headers(client)
    plan = {"code": "free", "name": "Free", "price_monthly_cents": 0, "max_branches": 1}
    made = await client.post("/api/v1/admin/plans", json=plan, headers=admin)
    assert made.status_code == 201, made.text
    owner, business_id = await shop(client, plan_id=made.json()["id"])
    return admin, owner, business_id


async def test_free_shop_stays_open_after_its_trial(client: AsyncClient) -> None:
    admin, owner, business_id = await _free_shop(client)
    await client.put("/api/v1/addons/tips", json={"on": True}, headers=owner)
    await end_trial(business_id)

    # Before the hourly job, the admin list already shows it as active, not as ended.
    active = (await client.get(f"{BUSINESSES}?plan_status=active", headers=admin)).json()
    assert [b["subscription_status"] for b in active["items"]] == ["active"]
    assert (await client.get(f"{BUSINESSES}?plan_status=expired", headers=admin)).json()["total"] == 0

    assert (await client.get("/api/v1/branches", headers=owner)).status_code == 200
    me = (await client.get("/api/v1/auth/me", headers=owner)).json()["subscription"]
    assert me["status"] == "active" and me["blocked"] is False and me["free_plan"] is True
    # The plan's own limits still hold, and only the add-on that was turned on is left.
    more = await client.post("/api/v1/branches", json={"name": "Second"}, headers=owner)
    assert more.status_code == 403 and more.json()["error"]["code"] == "plan_limit"
    addons = (await client.get("/api/v1/addons", headers=owner)).json()
    assert [a["code"] for a in addons if a["usable"]] == ["tips"]

    # It pays nothing, so it is neither a lost trial nor a new paying shop in the reports.
    month = (await client.get("/api/v1/admin/reports", headers=admin)).json()["months"][-1]
    assert month["trials_ended"] == month["conversions"] == month["paying_end"] == 0


async def test_hourly_job_keeps_free_shops_open(client: AsyncClient) -> None:
    _, owner, business_id = await _free_shop(client)
    await end_trial(business_id)
    await jobs.run_recorded("expire_trials", jobs.expire_trials, maker=SessionLocal)
    me = (await client.get("/api/v1/auth/me", headers=owner)).json()["subscription"]
    assert me["status"] == "active" and me["blocked"] is False
    told = (await client.get("/api/v1/notifications", headers=owner)).json()["items"]
    assert any("stays open" in n["title"] for n in told)
