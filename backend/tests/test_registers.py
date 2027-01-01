"""Registers: pairing a device, the shared cash drawer, the time clock and user locations."""

import re
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_auth import register
from tests.test_business import add_user, bearer

API = "/api/v1"


async def _call(
    client: AsyncClient,
    method: str,
    who: dict[str, str],
    path: str,
    body: dict[str, Any] | None = None,
    code: int = 200,
    device: str | None = None,
) -> Any:
    headers = bearer(who) | ({"X-Register-Token": device} if device else {})
    response = await client.request(method, f"{API}/{path}", json=body, headers=headers)
    assert response.status_code == code, response.text
    return response.json() if response.content else None


async def test_registers_drawer_and_time_clock(client: AsyncClient) -> None:
    owner = await register(client)
    main = (await _call(client, "GET", owner, "branches"))[0]
    uptown = await _call(client, "POST", owner, "branches", {"name": "Uptown"}, 201)

    front = await _call(client, "POST", owner, "registers", {"name": "Front", "branch_id": main["id"]}, 201)
    assert re.fullmatch(r"\d{4}-\d{4}", front["pair_code"]) and not front["paired"]
    await _call(client, "POST", owner, "registers", {"name": "front", "branch_id": main["id"]}, code=409)
    side = await _call(client, "POST", owner, "registers", {"name": "Side", "branch_id": uptown["id"]}, 201)

    cashier = await add_user(client, owner, Role.Cashier)
    await _call(client, "GET", cashier, "registers", code=403)

    # The cashier types the code on the shop device; the code works once.
    await _call(client, "POST", cashier, "registers/pair", {"code": "WRONG-CODE"}, code=400)
    paired = await _call(
        client,
        "POST",
        cashier,
        "registers/pair",
        {"code": front["pair_code"].replace("-", ""), "device_name": "iPad 1"},
    )
    device = paired["device_token"]
    assert paired["device"]["paired"] and paired["device"]["device_name"] == "iPad 1"
    await _call(client, "POST", cashier, "registers/pair", {"code": front["pair_code"]}, code=400)

    # Not a register without the device token.
    await _call(client, "GET", cashier, "register", code=409)
    here = await _call(client, "GET", cashier, "register", device=device)
    assert here["allowed_here"] and here["can_use_drawer"] and here["device"]["drawer"] is None

    # One shared drawer: start, pay in / out, end with a count.
    await _call(
        client,
        "POST",
        cashier,
        "register/drawer/move",
        {"kind": "pay_in", "amount": "5", "note": "x"},
        409,
        device,
    )
    await _call(client, "POST", cashier, "register/drawer/start", {"opening_cash": "200.00"}, device=device)
    await _call(client, "POST", cashier, "register/drawer/start", {"opening_cash": "1"}, 409, device)
    await _call(
        client,
        "POST",
        cashier,
        "register/drawer/move",
        {"kind": "pay_in", "amount": "20", "note": "Change"},
        device=device,
    )
    await _call(
        client,
        "POST",
        cashier,
        "register/drawer/move",
        {"kind": "pay_out", "amount": "1000", "note": "Too much"},
        422,
        device,
    )
    here = await _call(
        client,
        "POST",
        cashier,
        "register/drawer/move",
        {"kind": "pay_out", "amount": "50", "note": "Ice"},
        device=device,
    )
    assert here["device"]["drawer"]["expected_cash"] == "170.00"

    # Can't move or turn off a register while its drawer is open.
    await _call(client, "PATCH", owner, f"registers/{front['id']}", {"branch_id": uptown["id"]}, 409)

    # Anyone allowed here can end it (the owner's PIN on the same device works the same way).
    ended = await _call(
        client, "POST", cashier, "register/drawer/end", {"counted_cash": "165"}, device=device
    )
    assert ended["expected_cash"] == "170.00" and ended["difference"] == "-5.00"
    assert ended["pay_in"] == "20.00" and ended["pay_out"] == "50.00"
    page = await _call(client, "GET", owner, "drawers")
    assert page["total"] == 1 and page["items"][0]["closed_by"] == "Cashier One"
    detail = await _call(client, "GET", owner, f"drawers/{ended['id']}")
    assert [e["kind"] for e in detail["events"]] == ["pay_in", "pay_out"]
    await _call(client, "DELETE", owner, f"registers/{front['id']}", code=409)

    # Time clock: clock in here, then move to Uptown mid-day.
    clocked = await _call(client, "POST", cashier, "register/clock", {"action": "in"}, device=device)
    assert clocked["clock"]["clocked_in"] and clocked["clock"]["branch_name"] == "Main branch"
    await _call(client, "POST", cashier, "register/clock", {"action": "in"}, 409, device)
    side_code = (await _call(client, "POST", owner, f"registers/{side['id']}/code"))["pair_code"]
    uptown_device = (await _call(client, "POST", cashier, "registers/pair", {"code": side_code}))[
        "device_token"
    ]
    moved = await _call(client, "POST", cashier, "register/clock", {"action": "in"}, device=uptown_device)
    assert moved["ended_elsewhere"] == "Main branch" and moved["clock"]["branch_name"] == "Uptown"

    cards = await _call(client, "GET", owner, "timecards")
    assert [c["branch_name"] for c in cards["items"]] == ["Uptown", "Main branch"]
    open_card = cards["items"][0]
    assert open_card["clock_out"] is None
    # A manager fixes the times; the entry shows as edited.
    start = datetime.now(UTC) - timedelta(hours=3)
    await _call(
        client,
        "PUT",
        owner,
        f"timecards/{open_card['id']}",
        {"clock_in": start.isoformat(), "clock_out": (start + timedelta(hours=2)).isoformat()},
        200,
    )
    await _call(
        client,
        "PUT",
        owner,
        f"timecards/{open_card['id']}",
        {"clock_in": start.isoformat(), "clock_out": None},
        422,
    )
    fixed = (await _call(client, "GET", owner, "timecards"))["items"]
    assert any(c["edited"] and c["hours"] == "2.00" for c in fixed)
    await _call(client, "POST", cashier, "register/clock", {"action": "out"}, 409, uptown_device)

    # Locations: the cashier may only work Uptown now.
    users = await _call(client, "GET", owner, "team/users")
    cashier_row = next(u for u in users if u["username"] == "cashier.one")
    saved = await _call(
        client, "PATCH", owner, f"team/users/{cashier_row['id']}", {"branch_ids": [uptown["id"]]}
    )
    assert saved["branch_ids"] == [uptown["id"]]
    here = await _call(client, "GET", cashier, "register", device=device)
    assert not here["allowed_here"]
    await _call(client, "POST", cashier, "register/drawer/start", {"opening_cash": "100"}, 403, device)
    await _call(client, "POST", cashier, "register/clock", {"action": "in"}, 403, device)
    assert (await _call(client, "GET", cashier, "register", device=uptown_device))["allowed_here"]

    # Unpairing stops the device; a new code pairs another one.
    await _call(client, "POST", owner, f"registers/{front['id']}/unpair")
    await _call(client, "GET", cashier, "register", code=409, device=device)
    rows = await _call(client, "GET", owner, "registers")
    assert [(r["name"], r["paired"]) for r in rows] == [("Front", False), ("Side", True)]
    await _call(client, "DELETE", owner, f"registers/{side['id']}", code=200)


async def test_registers_stay_in_their_shop(client: AsyncClient) -> None:
    owner = await register(client)
    main = (await _call(client, "GET", owner, "branches"))[0]
    front = await _call(client, "POST", owner, "registers", {"name": "Front", "branch_id": main["id"]}, 201)
    other = await register(client, username="other.owner", email="other@example.com", phone="2025550199")
    # Another shop can't use this shop's code or see its registers.
    await _call(client, "POST", other, "registers/pair", {"code": front["pair_code"]}, code=400)
    await _call(client, "PATCH", other, f"registers/{front['id']}", {"name": "Mine"}, 404)
    await _call(client, "POST", other, "registers", {"name": "X", "branch_id": main["id"]}, 422)
    assert await _call(client, "GET", other, "registers") == []
