"""Drawers end by themselves overnight, start with the first PIN of the day, and any cashier can
sell on any register's drawer."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import select

from app.core.database import SessionLocal
from app.modules.auth.models import Role
from app.modules.registers.models import DrawerSession
from app.modules.registers.service import _last_cutoff, close_overnight
from tests.test_business import add_user
from tests.test_registers import _call
from tests.test_stock_ops import _shop


async def _nightly(now: datetime | None = None) -> str:
    async with SessionLocal() as session:
        return await close_overnight(session, now)


async def _opened(drawer_id: str, at: datetime) -> None:
    async with SessionLocal() as session:
        drawer = await session.scalar(select(DrawerSession).where(DrawerSession.id == UUID(drawer_id)))
        assert drawer is not None
        drawer.opened_at = at
        await session.commit()


async def _device(client: AsyncClient, owner: dict[str, str], branch_id: str, name: str) -> str:
    made = await _call(client, "POST", owner, "registers", {"name": name, "branch_id": branch_id}, 201)
    paired = await _call(client, "POST", owner, "registers/pair", {"code": made["pair_code"]})
    return str(paired["device_token"])


def test_cutoff_is_the_shops_own_midnight() -> None:
    now = datetime(2026, 7, 2, 6, 30, tzinfo=UTC)  # 2:30 AM in New York, 11:30 PM (Jul 1) in Los Angeles
    assert _last_cutoff(now, "America/New_York", "00:00") == datetime(2026, 7, 2, 4, tzinfo=UTC)
    assert _last_cutoff(now, "America/Los_Angeles", "00:00") == datetime(2026, 7, 1, 7, tzinfo=UTC)
    # A shop open until 2 AM ends its drawers at 3 AM.
    assert _last_cutoff(now, "America/New_York", "03:00") == datetime(2026, 7, 1, 7, tzinfo=UTC)


async def test_drawer_ends_overnight_and_is_counted_next_day(client: AsyncClient) -> None:
    s = await _shop(client)
    owner = s["owner"]
    cashier = await add_user(client, owner, Role.Cashier)
    dev = await _device(client, owner, s["main"]["id"], "Front")
    here = await _call(client, "POST", cashier, "register/drawer/start", {"opening_cash": "100"}, device=dev)
    first = here["device"]["drawer"]["id"]
    assert await _nightly() == "Ended 0 drawers"  # started today

    now = datetime.now(UTC)
    await _opened(first, now - timedelta(days=1, minutes=1))
    await _call(client, "PUT", owner, "settings/drawer", {"auto_close": False})
    assert await _nightly() == "Ended 0 drawers"
    await _call(client, "PUT", owner, "settings/drawer", {"auto_close": True, "auto_close_at": "25:00"}, 422)
    await _call(client, "PUT", owner, "settings/drawer", {"auto_close": True, "starting_cash": "100"})
    assert await _nightly() == "Ended 1 drawers"
    assert await _nightly() == "Ended 0 drawers"

    here = await _call(client, "GET", cashier, "register", device=dev)
    assert here["device"]["drawer"] is None and float(here["starting_cash"]) == 100
    assert here["uncounted"]["id"] == first and here["uncounted"]["expected_cash"] == "100.00"
    waiting = await _call(client, "GET", owner, "drawers?status=uncounted")
    assert waiting["total"] == 1 and waiting["items"][0]["auto_closed"]
    assert waiting["items"][0]["difference"] is None

    # A count that is off needs a manager when the shop asks for it, and then nothing is started.
    await _call(client, "PUT", owner, "settings/approvals", {"cash_difference": True})
    start = {"opening_cash": "100", "last_counted": "90"}
    await _call(client, "POST", cashier, "register/drawer/start", start, 403, dev)
    here = await _call(client, "GET", cashier, "register", device=dev)
    assert here["device"]["drawer"] is None and here["uncounted"]
    start["last_counted"] = "100"
    here = await _call(client, "POST", cashier, "register/drawer/start", start, device=dev)
    second = here["device"]["drawer"]["id"]
    assert here["uncounted"] is None
    done = await _call(client, "GET", owner, f"drawers/{first}")
    assert done["counted_cash"] == "100.00" and done["closed_by"] == "Cashier One" and done["auto_closed"]

    # Started without counting: a manager adds the count later in Cash drawers.
    await _call(client, "POST", owner, f"drawers/{second}/count", {"counted_cash": "1"}, 409)  # still open
    await _opened(second, now - timedelta(days=1))
    await _nightly()
    await _call(client, "POST", cashier, "register/drawer/start", {"opening_cash": "100"}, device=dev)
    await _call(client, "POST", cashier, f"drawers/{second}/count", {"counted_cash": "95"}, 403)
    late = await _call(client, "POST", owner, f"drawers/{second}/count", {"counted_cash": "95"})
    assert late["difference"] == "-5.00"
    await _call(client, "POST", owner, f"drawers/{second}/count", {"counted_cash": "95"}, 409)


async def test_any_cashier_sells_on_any_drawer(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, mango = s["owner"], s["main"], s["mango"]
    await _call(client, "PUT", owner, "settings/age_check", {"enabled": False})
    roles = await _call(client, "GET", owner, "team/roles")
    role_id = next(r["id"] for r in roles if r["name"] == "Cashier")
    devices = [await _device(client, owner, main["id"], f"Counter {i}") for i in (1, 2, 3)]
    pins = {"Ali": "4101", "Sara": "4102", "John": "4103"}
    for name, pin in pins.items():
        person = {"username": f"c.{name.lower()}", "name": name, "role_id": role_id, "pin": pin}
        await _call(client, "POST", owner, "team/users", person, 201)

    sale: dict[str, Any] = {
        "lines": [{"variant_id": mango["id"], "quantity": "1"}],
        "payments": [{"method": "cash", "amount": "20", "tendered": "20"}],
    }
    sellers = []
    for i, device in enumerate(devices):
        for name, pin in pins.items():
            who = await _call(client, "POST", owner, "auth/pin", {"pin": pin}, device=device)
            here = await _call(client, "GET", who, "register", device=device)
            # The first cashier of the day starts it; the others just use it.
            if here["device"]["drawer"] is None:
                opening = {"opening_cash": "100"}
                await _call(client, "POST", who, "register/drawer/start", opening, device=device)
            made = await _call(client, "POST", who, "register/sales", sale, 201, device)
            assert made["cashier"] == name and made["register_name"] == f"Counter {i + 1}"
            sellers.append(name)
    assert len(sellers) == 9
    drawers = (await _call(client, "GET", owner, "drawers?status=open"))["items"]
    assert len(drawers) == 3
    # Each drawer holds its own three sales, whoever made them.
    assert {(d["cash_sales"], d["expected_cash"]) for d in drawers} == {("60.00", "160.00")}
