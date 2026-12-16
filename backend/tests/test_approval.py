"""Manager approval on a register: pay outs and cash differences can need a manager's PIN."""

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_auth import register
from tests.test_business import add_user
from tests.test_registers import _call


async def test_manager_approves_with_their_pin(client: AsyncClient) -> None:
    owner = await register(client)
    main = (await _call(client, "GET", owner, "branches"))[0]
    front = await _call(client, "POST", owner, "registers", {"name": "Front", "branch_id": main["id"]}, 201)
    await add_user(client, owner, Role.Manager)  # PIN 4322, may approve
    cashier = await add_user(client, owner, Role.Cashier)  # PIN 4321
    device = (await _call(client, "POST", cashier, "registers/pair", {"code": front["pair_code"]}))[
        "device_token"
    ]

    # Off by default: nothing asks.
    settings = await _call(client, "GET", owner, "settings")
    assert settings["approvals"] == {
        "pay_out": False,
        "pay_out_over": "0",
        "cash_difference": False,
        "cash_difference_over": "5",
    }
    await _call(client, "PUT", cashier, "settings/approvals", {"pay_out": True}, code=403)
    await _call(
        client,
        "PUT",
        owner,
        "settings/approvals",
        {"pay_out": True, "pay_out_over": "20", "cash_difference": True, "cash_difference_over": "5"},
    )

    await _call(client, "POST", cashier, "register/drawer/start", {"opening_cash": "100"}, device=device)
    small = {"kind": "pay_out", "amount": "10", "note": "Ice"}
    await _call(client, "POST", cashier, "register/drawer/move", small, device=device)

    big = {"kind": "pay_out", "amount": "30", "note": "Supplies"}
    asked = await client.post(
        "/api/v1/register/drawer/move",
        json=big,
        headers={"Authorization": f"Bearer {cashier['access_token']}", "X-Register-Token": device},
    )
    assert asked.status_code == 403 and asked.json()["error"]["code"] == "approval_needed"
    # Their own PIN doesn't count; a wrong PIN doesn't either.
    await _call(client, "POST", cashier, "register/drawer/move", big | {"approver_pin": "4321"}, 400, device)
    await _call(client, "POST", cashier, "register/drawer/move", big | {"approver_pin": "9999"}, 400, device)
    await _call(
        client, "POST", cashier, "register/drawer/move", big | {"approver_pin": "4322"}, device=device
    )

    # Expected 60; counted 50 is $10 short: needs approval too.
    end = {"counted_cash": "50"}
    await _call(client, "POST", cashier, "register/drawer/end", end, 403, device)
    ended = await _call(
        client, "POST", cashier, "register/drawer/end", end | {"approver_pin": "4322"}, device=device
    )
    assert ended["close_approved_by"] == "Manager One"

    detail = await _call(client, "GET", owner, f"drawers/{ended['id']}")
    approved = [e["approved_by"] for e in detail["events"]]
    assert approved == [None, "Manager One"]

    # People who may approve never need a second PIN.
    await _call(client, "POST", owner, "register/drawer/start", {"opening_cash": "100"}, device=device)
    await _call(client, "POST", owner, "register/drawer/move", big, device=device)
