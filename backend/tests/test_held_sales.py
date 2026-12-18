"""Sales on hold: park a cart, see it on another register at the location, resume it once, delete."""

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_business import add_user
from tests.test_registers import _call
from tests.test_stock_ops import _shop


async def test_hold_and_resume(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, uptown, mango, mint = s["owner"], s["main"], s["uptown"], s["mango"], s["mint"]
    cashier = await add_user(client, owner, Role.Cashier)

    async def pair(name: str, branch: str) -> str:
        reg = await _call(client, "POST", owner, "registers", {"name": name, "branch_id": branch}, 201)
        return str(
            (await _call(client, "POST", cashier, "registers/pair", {"code": reg["pair_code"]}))[
                "device_token"
            ]
        )

    front, back = await pair("Front", main["id"]), await pair("Back", main["id"])
    other = await pair("Uptown till", uptown["id"])

    cart = {
        "name": "Blue jacket",
        "lines": [
            {"variant_id": mango["id"], "quantity": "2"},
            {"variant_id": mint["id"], "quantity": "1", "discount": {"kind": "percent", "value": "10"}},
        ],
    }
    await _call(client, "POST", cashier, "register/held", cart, 409)  # not a register
    held = await _call(client, "POST", cashier, "register/held", cart, 201, front)
    assert held["name"] == "Blue jacket" and held["total"] == "58.00" and held["item_count"] == "3.000"
    assert held["summary"] == "Geek Bar · Mango x2, Geek Bar · Mint"
    assert held["cashier"] == "Cashier One" and held["register_name"] == "Front"
    assert held["cart"]["lines"][1]["discount"]["value"] == "10"

    # Any register at the location sees it; another location doesn't.
    assert [h["id"] for h in await _call(client, "GET", cashier, "register/held", device=back)] == [
        held["id"]
    ]
    assert await _call(client, "GET", cashier, "register/held", device=other) == []
    await _call(client, "POST", cashier, f"register/held/{held['id']}/resume", code=404, device=other)

    # Resuming loads it back and takes it off the list, so it can't be picked up twice.
    got = await _call(client, "POST", cashier, f"register/held/{held['id']}/resume", device=back)
    assert float(got["cart"]["lines"][0]["quantity"]) == 2
    assert await _call(client, "GET", cashier, "register/held", device=front) == []
    await _call(client, "POST", cashier, f"register/held/{held['id']}/resume", code=404, device=front)

    # Delete one; stock was never touched.
    again = await _call(client, "POST", cashier, "register/held", cart | {"name": " "}, 201, front)
    assert again["name"] is None
    await _call(client, "DELETE", cashier, f"register/held/{again['id']}", code=204, device=front)
    assert await _call(client, "GET", cashier, "register/held", device=front) == []
    page = await _call(client, "GET", owner, f"inventory?branch_id={main['id']}")
    assert {r["variant_name"]: r["on_hand"] for r in page["items"]}["Mango"] == "10.000"

    # Needs sales.sell; an empty cart can't be held.
    await _call(client, "POST", cashier, "register/held", {"lines": []}, 422, front)
