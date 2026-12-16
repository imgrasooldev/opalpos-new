"""Jobs and hourly pay: picking the job at clock-in, rates kept on the shift, pay rates permission."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import update

from app.core.database import SessionLocal
from app.modules.auth.models import Role
from app.modules.registers.models import TimeEntry
from tests.test_auth import register
from tests.test_business import add_user
from tests.test_registers import _call


async def test_jobs_rates_and_clock_in(client: AsyncClient) -> None:
    owner = await register(client)
    main = (await _call(client, "GET", owner, "branches"))[0]
    manager = await add_user(client, owner, Role.Manager)

    cashier_job = await _call(client, "POST", owner, "jobs", {"name": "Cashier", "hourly_rate": "15"}, 201)
    lead = await _call(client, "POST", owner, "jobs", {"name": "Shift lead", "hourly_rate": "18.50"}, 201)
    await _call(client, "POST", owner, "jobs", {"name": "cashier"}, code=409)

    # The default Manager role can see jobs but not pay, and can't change them.
    await _call(client, "POST", manager, "jobs", {"name": "Stock"}, code=403)
    stock = await _call(client, "POST", owner, "jobs", {"name": "Stock"}, 201)
    listed = await _call(client, "GET", manager, "jobs")
    assert len(listed) == 3 and all(j["hourly_rate"] is None for j in listed)

    cashier = await add_user(client, owner, Role.Cashier)
    users = await _call(client, "GET", owner, "team/users")
    cashier_id = next(u["id"] for u in users if u["username"] == "cashier.one")
    await _call(
        client,
        "PUT",
        manager,
        f"team/users/{cashier_id}/jobs",
        [{"job_id": cashier_job["id"], "hourly_rate": "16"}],
        code=403,
    )
    jobs = await _call(
        client,
        "PUT",
        owner,
        f"team/users/{cashier_id}/jobs",
        [{"job_id": cashier_job["id"]}, {"job_id": lead["id"], "hourly_rate": "19"}],
    )
    assert {j["name"]: j["pay_rate"] for j in jobs} == {"Cashier": "15.00", "Shift lead": "19.00"}
    row = next(u for u in await _call(client, "GET", manager, "team/users") if u["id"] == cashier_id)
    assert [j["name"] for j in row["jobs"]] == ["Cashier", "Shift lead"] and row["jobs"][0][
        "pay_rate"
    ] is None

    # Clock in: with two jobs they pick one.
    front = await _call(client, "POST", owner, "registers", {"name": "Front", "branch_id": main["id"]}, 201)
    device = (await _call(client, "POST", cashier, "registers/pair", {"code": front["pair_code"]}))[
        "device_token"
    ]
    here = await _call(client, "GET", cashier, "register", device=device)
    assert [j["name"] for j in here["jobs"]] == ["Cashier", "Shift lead"]
    await _call(client, "POST", cashier, "register/clock", {"action": "in"}, 409, device)
    await _call(
        client, "POST", cashier, "register/clock", {"action": "in", "job_id": stock["id"]}, 422, device
    )
    clocked = await _call(
        client, "POST", cashier, "register/clock", {"action": "in", "job_id": lead["id"]}, device=device
    )
    assert clocked["clock"]["job_name"] == "Shift lead"

    # A raise later doesn't change this shift's pay.
    await _call(
        client,
        "PUT",
        owner,
        f"team/users/{cashier_id}/jobs",
        [{"job_id": cashier_job["id"]}, {"job_id": lead["id"], "hourly_rate": "25"}],
    )
    async with SessionLocal() as session:
        await session.execute(
            update(TimeEntry).values(
                clock_in=datetime.now(UTC) - timedelta(hours=2), clock_out=datetime.now(UTC)
            )
        )
        await session.commit()
    cards = await _call(client, "GET", owner, "timecards")
    entry = cards["items"][0]
    assert entry["job_name"] == "Shift lead" and entry["hourly_rate"] == "19.00"
    assert entry["pay"] == "38.00" and cards["total_pay"] == "38.00"
    hidden = await _call(client, "GET", manager, "timecards")
    assert hidden["items"][0]["pay"] is None and hidden["total_pay"] is None

    # A job with shifts can't be deleted (turn it off); an unused one can.
    await _call(client, "DELETE", owner, f"jobs/{lead['id']}", code=409)
    await _call(client, "DELETE", owner, f"jobs/{stock['id']}", code=204)
