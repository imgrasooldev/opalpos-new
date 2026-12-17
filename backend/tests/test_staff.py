"""Departments, home location and transfers (with history and scheduled dates)."""

import uuid
from datetime import date, timedelta
from typing import Any

from httpx import AsyncClient

from app.core.database import SessionLocal
from app.modules.auth.models import Role
from app.modules.staff.models import StaffMove
from app.modules.staff.service import apply_due, today_for
from tests.test_auth import register
from tests.test_business import add_user, bearer
from tests.test_registers import _call


async def test_departments_and_transfers(client: AsyncClient) -> None:
    owner = await register(client)
    main = (await _call(client, "GET", owner, "branches"))[0]
    uptown = await _call(client, "POST", owner, "branches", {"name": "Uptown"}, 201)

    manager = await add_user(client, owner, Role.Manager)
    users = await _call(client, "GET", owner, "team/users")
    manager_id = next(u["id"] for u in users if u["username"] == "manager.one")

    vape = await _call(
        client,
        "POST",
        owner,
        "departments",
        {"branch_id": main["id"], "name": "Vape counter", "manager_id": manager_id},
        201,
    )
    assert vape["manager_name"] == "Manager One" and vape["staff"] == 0
    await _call(
        client, "POST", owner, "departments", {"branch_id": main["id"], "name": "vape COUNTER"}, code=409
    )
    glass = await _call(
        client, "POST", owner, "departments", {"branch_id": uptown["id"], "name": "Glass"}, 201
    )
    # Managers need the password log-in, cashiers can't manage.
    await _call(client, "GET", manager, "departments")

    # A new cashier joins the Vape counter at Main; history starts with "Joined".
    roles = await _call(client, "GET", owner, "team/roles")
    cashier_role = next(r["id"] for r in roles if r["name"] == "Cashier")
    sara = await _call(
        client,
        "POST",
        owner,
        "team/users",
        {
            "username": "sara",
            "name": "Sara",
            "role_id": cashier_role,
            "pin": "5555",
            "home_branch_id": main["id"],
            "department_id": vape["id"],
        },
        201,
    )
    assert sara["department_name"] == "Vape counter" and sara["home_branch_id"] == main["id"]
    # The department's manager can let Sara switch in on their device.
    switched = await client.post("/api/v1/auth/pin", json={"pin": "5555"}, headers=bearer(manager))
    assert switched.status_code == 200, switched.text

    # A department of another location can't be picked.
    await _call(
        client,
        "POST",
        owner,
        f"team/users/{sara['id']}/transfer",
        {"branch_id": main["id"], "department_id": glass["id"]},
        code=422,
    )
    await _call(
        client,
        "POST",
        owner,
        f"team/users/{sara['id']}/transfer",
        {"branch_id": main["id"], "department_id": vape["id"]},
        code=422,
    )
    await _call(
        client,
        "POST",
        owner,
        f"team/users/{sara['id']}/transfer",
        {"branch_id": main["id"], "effective_on": str(date.today() - timedelta(days=3))},
        code=422,
    )

    # Transfer now: Uptown · Glass, access only there.
    moved = await _call(
        client,
        "POST",
        owner,
        f"team/users/{sara['id']}/transfer",
        {"branch_id": uptown["id"], "department_id": glass["id"], "reason": "Short staffed"},
        201,
    )
    assert moved["status"] == "done" and moved["from_place"] == f"{main['name']} · Vape counter"
    assert moved["to_place"] == "Uptown · Glass" and moved["by_name"]
    row = next(u for u in await _call(client, "GET", owner, "team/users") if u["id"] == sara["id"])
    assert row["branch_ids"] == [uptown["id"]] and row["department_name"] == "Glass"
    # No longer Vape counter staff: the manager can't switch her in any more.
    no = await client.post("/api/v1/auth/pin", json={"pin": "5555"}, headers=bearer(manager))
    assert no.status_code == 400

    # A department with people can't be deleted; an empty one can.
    await _call(client, "DELETE", owner, f"departments/{glass['id']}", code=409)
    spare = await _call(client, "POST", owner, "departments", {"branch_id": main["id"], "name": "Spare"}, 201)
    await _call(client, "DELETE", owner, f"departments/{spare['id']}", code=204)

    # Scheduled: back to Main next week, keeping Uptown access. One waiting transfer at a time.
    later = str(date.today() + timedelta(days=7))
    waiting = await _call(
        client,
        "POST",
        owner,
        f"team/users/{sara['id']}/transfer",
        {"branch_id": main["id"], "effective_on": later, "keep_access": True},
        201,
    )
    assert waiting["status"] == "scheduled"
    await _call(
        client, "POST", owner, f"team/users/{sara['id']}/transfer", {"branch_id": main["id"]}, code=409
    )
    assert "0 transfer(s) made" in await _run_due()

    # When its day comes the hourly job makes it.
    async with SessionLocal() as session:
        move = await session.get(StaffMove, uuid.UUID(waiting["id"]))
        assert move is not None
        # The shop's own today (its time zone), not this machine's: due, and the newest of the day.
        move.effective_on = await today_for(session, move.business_id)
        await session.commit()
    assert "1 transfer(s) made" in await _run_due()
    row = next(u for u in await _call(client, "GET", owner, "team/users") if u["id"] == sara["id"])
    assert sorted(row["branch_ids"]) == sorted([uptown["id"], main["id"]]) and row["department_id"] is None
    assert row["home_branch_id"] == main["id"]

    history = await _call(client, "GET", owner, f"team/transfers?user_id={sara['id']}")
    assert [h["status"] for h in history] == ["done", "done", "done"]
    assert history[-1]["reason"] == "Joined the team"

    # Cancelling only works while waiting; cashiers can't transfer anyone.
    await _call(client, "POST", owner, f"team/transfers/{waiting['id']}/cancel", code=409)
    cashier = await add_user(client, owner, Role.Cashier)
    await _call(
        client, "POST", cashier, f"team/users/{sara['id']}/transfer", {"branch_id": main["id"]}, code=403
    )
    await _call(client, "POST", cashier, "departments", {"branch_id": main["id"], "name": "X"}, code=403)


async def _run_due() -> Any:
    async with SessionLocal() as session:
        return await apply_due(session)


async def test_clocked_in_person_waits(client: AsyncClient) -> None:
    owner = await register(client)
    main = (await _call(client, "GET", owner, "branches"))[0]
    uptown = await _call(client, "POST", owner, "branches", {"name": "Uptown"}, 201)
    counter = await _call(
        client, "POST", owner, "departments", {"branch_id": main["id"], "name": "Counter"}, 201
    )
    front = await _call(
        client,
        "POST",
        owner,
        "registers",
        {"name": "Front", "branch_id": main["id"], "department_id": counter["id"]},
        201,
    )
    assert front["department_name"] == "Counter"
    cashier = await add_user(client, owner, Role.Cashier)
    device = (await _call(client, "POST", cashier, "registers/pair", {"code": front["pair_code"]}))[
        "device_token"
    ]
    await _call(client, "POST", cashier, "register/clock", {"action": "in"}, device=device)
    users = await _call(client, "GET", owner, "team/users")
    cashier_id = next(u["id"] for u in users if u["username"] == "cashier.one")

    busy = await client.post(
        f"/api/v1/team/users/{cashier_id}/transfer", json={"branch_id": uptown["id"]}, headers=bearer(owner)
    )
    assert busy.status_code == 409 and "clocked in" in busy.json()["error"]["message"]

    # The shift is recorded against the register's department.
    cards = await _call(client, "GET", owner, "timecards")
    assert cards["items"]
    # A register's department must be at its location.
    other = await _call(
        client, "POST", owner, "departments", {"branch_id": uptown["id"], "name": "Other"}, 201
    )
    await _call(client, "PATCH", owner, f"registers/{front['id']}", {"department_id": other["id"]}, code=422)
    await _call(client, "PATCH", owner, f"registers/{front['id']}", {"department_id": None})
