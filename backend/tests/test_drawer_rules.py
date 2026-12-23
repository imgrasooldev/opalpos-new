"""Shared drawer used by several cashiers, safe drops, counts, blind count, and transfers mid-day."""

from typing import Any

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_auth import register
from tests.test_business import add_user, bearer
from tests.test_registers import _call


async def _second_cashier(client: AsyncClient, owner: dict[str, str]) -> dict[str, str]:
    roles = await _call(client, "GET", owner, "team/roles")
    role_id = next(r["id"] for r in roles if r["name"] == "Cashier")
    body = {"username": "cashier.two", "name": "Cashier Two", "role_id": role_id, "pin": "4329"}
    await _call(client, "POST", owner, "team/users", body, 201)
    tokens: dict[str, str] = await _call(client, "POST", owner, "auth/pin", {"pin": "4329"})
    return tokens


async def _setup(client: AsyncClient) -> dict[str, Any]:
    owner = await register(client)
    main = (await _call(client, "GET", owner, "branches"))[0]
    counter = await _call(
        client, "POST", owner, "departments", {"branch_id": main["id"], "name": "Counter"}, 201
    )
    a = await _call(
        client,
        "POST",
        owner,
        "registers",
        {"name": "A", "branch_id": main["id"], "department_id": counter["id"]},
        201,
    )
    b = await _call(client, "POST", owner, "registers", {"name": "B", "branch_id": main["id"]}, 201)
    ali = await add_user(client, owner, Role.Cashier)
    john = await _second_cashier(client, owner)
    dev_a = (await _call(client, "POST", ali, "registers/pair", {"code": a["pair_code"]}))["device_token"]
    dev_b = (await _call(client, "POST", ali, "registers/pair", {"code": b["pair_code"]}))["device_token"]
    return {"owner": owner, "main": main, "ali": ali, "john": john, "a": dev_a, "b": dev_b}


async def test_cashiers_share_drawers_and_count(client: AsyncClient) -> None:
    s = await _setup(client)
    ali, john, owner = s["ali"], s["john"], s["owner"]
    await _call(client, "POST", ali, "register/drawer/start", {"opening_cash": "100"}, device=s["a"])
    await _call(client, "POST", ali, "register/drawer/start", {"opening_cash": "50"}, device=s["b"])

    # Ali and John both use drawer A; Ali also uses B. Each entry keeps who did it.
    await _call(
        client,
        "POST",
        ali,
        "register/drawer/move",
        {"kind": "pay_in", "amount": "20", "note": "Change"},
        device=s["a"],
    )
    await _call(
        client,
        "POST",
        john,
        "register/drawer/move",
        {"kind": "pay_out", "amount": "5", "note": "Ice"},
        device=s["a"],
    )
    await _call(
        client,
        "POST",
        ali,
        "register/drawer/move",
        {"kind": "pay_in", "amount": "10", "note": "Change"},
        device=s["b"],
    )
    # A reason is needed for pay in / out, not for a safe drop.
    await _call(client, "POST", ali, "register/drawer/move", {"kind": "pay_in", "amount": "1"}, 422, s["a"])

    # Safe drop: cash leaves the drawer for the safe, and the reminder shows above the shop's amount.
    await _call(client, "PUT", owner, "settings/drawer", {"drop_over": "100"})
    here = await _call(client, "GET", ali, "register", device=s["a"])
    assert here["device"]["drawer"]["expected_cash"] == "115.00" and here["device"]["drawer"]["drop_due"]
    await _call(client, "POST", ali, "register/drawer/move", {"kind": "drop", "amount": "1000"}, 422, s["a"])
    here = await _call(
        client, "POST", ali, "register/drawer/move", {"kind": "drop", "amount": "60"}, device=s["a"]
    )
    assert here["device"]["drawer"]["expected_cash"] == "55.00" and not here["device"]["drawer"]["drop_due"]

    # Hand-over count: moves no cash, keeps what was expected.
    counted = await _call(client, "POST", ali, "register/drawer/count", {"counted_cash": "54"}, device=s["a"])
    assert counted["expected_cash"] == "55.00" and counted["difference"] == "-1.00"

    # Blind count: the cashier sees no expected cash; a manager still does.
    await _call(client, "PUT", owner, "settings/drawer", {"blind_count": True})
    here = await _call(client, "GET", john, "register", device=s["a"])
    assert here["device"]["drawer"]["expected_cash"] is None and here["device"]["drawer"]["blind"]
    counted = await _call(
        client, "POST", john, "register/drawer/count", {"counted_cash": "55"}, device=s["a"]
    )
    assert counted["expected_cash"] is None and counted["difference"] is None
    ended = await _call(client, "POST", john, "register/drawer/end", {"counted_cash": "55"}, device=s["a"])
    assert ended["expected_cash"] is None and ended["difference"] is None

    page = await _call(client, "GET", owner, "drawers?status=closed")
    drawer = page["items"][0]
    assert drawer["drops"] == "60.00" and drawer["difference"] == "0.00"
    detail = await _call(client, "GET", owner, f"drawers/{drawer['id']}")
    who = [(e["kind"], e["user_name"]) for e in detail["events"]]
    assert ("pay_out", "Cashier Two") in who and ("drop", "Cashier One") in who
    count = next(e for e in detail["events"] if e["kind"] == "count")
    assert count["expected"] == "55.00" and count["amount"] == "54.00"


async def test_transfer_mid_day_keeps_the_drawer_open(client: AsyncClient) -> None:
    s = await _setup(client)
    owner, ali, john = s["owner"], s["ali"], s["john"]
    uptown = await _call(client, "POST", owner, "branches", {"name": "Uptown"}, 201)
    vape = await _call(
        client, "POST", owner, "departments", {"branch_id": s["main"]["id"], "name": "Vape"}, 201
    )
    users = await _call(client, "GET", owner, "team/users")
    ali_id = next(u["id"] for u in users if u["username"] == "cashier.one")

    # Ali starts the shared drawer and clocks in on register A (department Counter).
    await _call(client, "POST", ali, "register/drawer/start", {"opening_cash": "100"}, device=s["a"])
    await _call(client, "POST", ali, "register/clock", {"action": "in"}, device=s["a"])

    # Moving someone who is clocked in asks first; with end_shift their shift ends now.
    path = f"team/users/{ali_id}/transfer"
    busy = await client.post(
        f"/api/v1/{path}",
        json={"branch_id": s["main"]["id"], "department_id": vape["id"]},
        headers=bearer(owner),
    )
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "clocked_in"
    await _call(
        client,
        "POST",
        owner,
        path,
        {"branch_id": s["main"]["id"], "department_id": vape["id"], "end_shift": True},
        201,
    )

    # The drawer Ali started stays open for John; Ali clocks in again in the new department.
    here = await _call(client, "GET", john, "register", device=s["a"])
    assert here["device"]["drawer"] is not None
    await _call(
        client,
        "POST",
        john,
        "register/drawer/move",
        {"kind": "pay_in", "amount": "5", "note": "x"},
        device=s["a"],
    )
    await _call(client, "POST", ali, "register/clock", {"action": "in"}, device=s["b"])
    cards = (await _call(client, "GET", owner, "timecards"))["items"]
    ended = next(c for c in cards if c["clock_out"])
    assert "transfer" in (ended["note"] or "")

    # Another location, mid-day: the open drawer Ali started at Main no longer blocks it.
    await _call(client, "POST", owner, path, {"branch_id": uptown["id"], "end_shift": True}, 201)
    users = await _call(client, "GET", owner, "team/users")
    moved = next(u for u in users if u["username"] == "cashier.one")
    assert moved["home_branch_id"] == uptown["id"]
    # They can't use Main's drawers any more (no access kept).
    await _call(
        client,
        "POST",
        ali,
        "register/drawer/move",
        {"kind": "pay_in", "amount": "5", "note": "x"},
        403,
        s["a"],
    )


async def test_printer_opens_the_drawer(client: AsyncClient) -> None:
    s = await _setup(client)
    ali, owner, dev = s["ali"], s["owner"], s["a"]
    epson = {"printer": {"kind": "epson", "address": "192.168.1.50"}}
    await _call(client, "PUT", ali, "register/printer", epson, 403, dev)  # cashiers can't set it
    await _call(client, "PUT", owner, "register/printer", epson, 409)  # not a register
    # Only devices on the shop's own network.
    for bad in (
        "8.8.8.8",
        "example.com",
        "192.168.1.50/path",
        "a@192.168.1.5",
        "192.168.1.5:99999",
        "",
        None,
    ):
        body = {"printer": {"kind": "star", "address": bad}}
        await _call(client, "PUT", owner, "register/printer", body, 422, dev)
    here = await _call(client, "PUT", owner, "register/printer", epson, device=dev)
    assert here["device"]["printer"] == {"kind": "epson", "address": "192.168.1.50", "secure": False}
    named = {"printer": {"kind": "star", "address": "Front.local:8080", "secure": True}}
    here = await _call(client, "PUT", owner, "register/printer", named, device=dev)
    assert here["device"]["printer"]["address"] == "front.local:8080"
    # The other register keeps its own setting, and a USB printer has no address.
    assert (await _call(client, "GET", ali, "register", device=s["b"]))["device"]["printer"] is None
    usb = {"printer": {"kind": "driver", "address": "8.8.8.8"}}
    here = await _call(client, "PUT", owner, "register/printer", usb, device=dev)
    assert here["device"]["printer"]["address"] is None

    # Opening it without a sale is kept with the person's name and moves no cash.
    await _call(client, "POST", ali, "register/drawer/open", {}, 409, dev)
    await _call(client, "POST", ali, "register/drawer/start", {"opening_cash": "100"}, device=dev)
    here = await _call(client, "POST", ali, "register/drawer/open", {}, device=dev)
    assert here["device"]["drawer"]["expected_cash"] == "100.00"
    detail = await _call(client, "GET", owner, f"drawers/{here['device']['drawer']['id']}")
    assert [(e["kind"], e["user_name"]) for e in detail["events"]] == [("open", "Cashier One")]
    here = await _call(client, "PUT", owner, "register/printer", {"printer": None}, device=dev)
    assert here["device"]["printer"] is None
