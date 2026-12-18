"""Inventory and purchasing permissions are split: a role can receive deliveries without ordering, and so on."""

from httpx import AsyncClient

from app.modules.team.permissions import DEFAULT_ROLES
from tests.test_registers import _call
from tests.test_stock_ops import _shop
from tests.test_team import add


async def test_split_stock_permissions(client: AsyncClient) -> None:
    s = await _shop(client)
    owner, main, uptown, mango = s["owner"], s["main"], s["uptown"], s["mango"]

    modules = {m["key"]: m for m in await _call(client, "GET", owner, "team/permissions")}
    assert modules["inventory"]["actions"] == [
        "view",
        "adjust",
        "transfer",
        "count",
        "expiry",
        "levels",
        "costs",
    ]
    assert modules["purchases"]["labels"]["receive"] == "Receive stock" and modules["inventory"]["hint"]
    assert modules["drawer"]["labels"] == {"use": "Use"}
    manager = next(p for name, p, _ in DEFAULT_ROLES if name == "Manager")
    assert "inventory.adjust" in manager and "purchases.receive" in manager and "inventory.costs" in manager

    supplier = await _call(client, "POST", owner, "suppliers", {"name": "Vape Wholesale"}, 201)
    body = {
        "supplier_id": supplier["id"],
        "branch_id": main["id"],
        "lines": [{"variant_id": mango["id"], "quantity": "5", "unit_cost": "9"}],
    }
    order = await _call(client, "POST", owner, "purchase-orders", body, 201)
    await _call(client, "POST", owner, f"purchase-orders/{order['id']}/order")

    role = await _call(
        client,
        "POST",
        owner,
        "team/roles",
        {
            "name": "Stock clerk",
            "permissions": ["inventory.view", "inventory.count", "purchases.view", "purchases.receive"],
        },
        201,
    )
    await add(
        client,
        owner,
        username="rita",
        name="Rita",
        role_id=role["id"],
        password="clerk-pass-1",
        pin="4321",
        branch_ids=[main["id"]],
    )
    rita = (
        await client.post("/api/v1/auth/login", json={"login": "rita", "password": "clerk-pass-1"})
    ).json()

    # She can receive the delivery and count stock...
    line = {"variant_id": mango["id"], "received": "5"}
    await _call(client, "POST", rita, f"purchase-orders/{order['id']}/receive", {"lines": [line]})
    count = await _call(client, "POST", rita, "inventory/counts", {"branch_id": main["id"]}, 201)
    await _call(client, "POST", rita, f"inventory/counts/{count['id']}/cancel")

    # ...but not order, add suppliers, adjust, transfer or change levels, and she doesn't see costs.
    await _call(client, "POST", rita, "purchase-orders", body, 403)
    await _call(client, "POST", rita, "suppliers", {"name": "Other"}, 403)
    adjust = {
        "branch_id": main["id"],
        "reason": "damaged",
        "lines": [{"variant_id": mango["id"], "quantity": "1"}],
    }
    await _call(client, "POST", rita, "inventory/adjust", adjust, 403)
    move = {
        "from_branch_id": main["id"],
        "to_branch_id": uptown["id"],
        "lines": [{"variant_id": mango["id"], "quantity": "1"}],
    }
    await _call(client, "POST", rita, "inventory/transfers", move, 403)
    await _call(
        client,
        "PUT",
        rita,
        "inventory/alert-settings",
        {"expiry_warn_days": 10, "stock_alert_email": False},
        403,
    )
    stock = await _call(client, "GET", rita, f"inventory?branch_id={main['id']}")
    assert stock["items"][0]["cost"] is None

    # "See costs" alone shows them.
    await _call(
        client,
        "PATCH",
        owner,
        f"team/roles/{role['id']}",
        {"permissions": role["permissions"] + ["inventory.costs"]},
    )
    stock = await _call(client, "GET", rita, f"inventory?branch_id={main['id']}")
    assert stock["items"][0]["cost"] is not None
