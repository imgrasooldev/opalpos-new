"""Card machines: set one up per register, send a payment, use it once in a sale; decline, void, Valor."""

from datetime import timedelta

import pytest
from httpx import AsyncClient

from app.modules.auth.models import Role
from app.modules.terminals.providers import Simulator
from tests.test_business import add_user
from tests.test_registers import _call
from tests.test_stock_ops import _shop


async def test_card_machine_payments(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Simulator, "DELAY", timedelta(0))
    s = await _shop(client)
    owner, main, uptown, mango = s["owner"], s["main"], s["uptown"], s["mango"]
    front = await _call(client, "POST", owner, "registers", {"name": "Front", "branch_id": main["id"]}, 201)
    cashier = await add_user(client, owner, Role.Cashier)
    device = (await _call(client, "POST", cashier, "registers/pair", {"code": front["pair_code"]}))[
        "device_token"
    ]

    # No machine yet.
    assert await _call(client, "GET", cashier, "register/terminal", device=device) is None
    await _call(client, "POST", cashier, "register/card-payments", {"amount": "5"}, 409, device)

    # Set-up needs registers.edit; the register must be at the same location.
    machine = {
        "name": "Front PAX",
        "branch_id": main["id"],
        "register_id": front["id"],
        "provider": "simulator",
    }
    await _call(client, "POST", cashier, "card-terminals", machine, 403)
    await _call(client, "POST", owner, "card-terminals", machine | {"branch_id": uptown["id"]}, 422)
    sim = await _call(client, "POST", owner, "card-terminals", machine, 201)
    assert sim["ready"] and sim["register_name"] == "Front" and sim["provider_name"].startswith("Test")
    await _call(client, "POST", owner, "card-terminals", machine | {"name": "Second"}, 409)
    # Valor needs its Channel ID and a 10-digit EPI; it says it isn't ready yet.
    valor = {"name": "Valor", "branch_id": main["id"], "provider": "valor", "settings": {"channel_id": "ABC"}}
    await _call(client, "POST", owner, "card-terminals", valor, 422)
    v = await _call(
        client,
        "POST",
        owner,
        "card-terminals",
        valor | {"settings": {"channel_id": "ABC", "epi": "2319916801"}},
        201,
    )
    assert not v["ready"] and v["note"] and v["settings"]["epi"] == "2319916801"
    assert len(await _call(client, "GET", owner, "card-terminals")) == 2

    here = await _call(client, "GET", cashier, "register/terminal", device=device)
    assert here["id"] == sim["id"]

    # A decline (.13), then an approval used in a sale.
    no = await _call(client, "POST", cashier, "register/card-payments", {"amount": "20.13"}, 201, device)
    no = await _call(client, "GET", cashier, f"register/card-payments/{no['id']}", device=device)
    assert no["status"] == "declined" and "insufficient" in no["message"]

    await _call(client, "POST", owner, "taxes", {"name": "Tax", "rate": "10"}, 201)
    cart = {
        "lines": [{"variant_id": mango["id"], "quantity": "1"}],
        "age": {"method": "entered", "birth_date": "1990-01-01"},
    }
    paid = await _call(client, "POST", cashier, "register/card-payments", {"amount": "22.00"}, 201, device)
    assert paid["status"] == "waiting" and paid["terminal_name"] == "Front PAX"
    paid = await _call(client, "GET", cashier, f"register/card-payments/{paid['id']}", device=device)
    assert paid["status"] == "approved" and paid["last4"] == "4242" and paid["auth_code"]

    def pay(payment_id: str, amount: str) -> dict[str, object]:
        return cart | {"payments": [{"method": "card", "amount": amount, "card_payment_id": payment_id}]}

    await _call(client, "POST", cashier, "register/sales", pay(no["id"], "22.00"), 409, device)  # declined
    await _call(
        client,
        "POST",
        cashier,
        "register/sales",
        pay(paid["id"], "21.00") | {"lines": [{"variant_id": mango["id"], "quantity": "1"}]},
        422,
        device,
    )
    cash = cart | {"payments": [{"method": "cash", "amount": "22.00", "card_payment_id": paid["id"]}]}
    await _call(client, "POST", cashier, "register/sales", cash, 422, device)
    sale = await _call(client, "POST", cashier, "register/sales", pay(paid["id"], "22.00"), 201, device)
    assert sale["payments"][0]["reference"].startswith("Visa · ••4242 · Auth ")
    # Used once only; a used payment can't be voided.
    await _call(client, "POST", cashier, "register/sales", pay(paid["id"], "22.00"), 409, device)
    await _call(client, "POST", cashier, f"register/card-payments/{paid['id']}/void", code=409, device=device)

    # Given up: void the approved charge.
    extra = await _call(client, "POST", cashier, "register/card-payments", {"amount": "9.99"}, 201, device)
    await _call(client, "GET", cashier, f"register/card-payments/{extra['id']}", device=device)
    voided = await _call(client, "POST", cashier, f"register/card-payments/{extra['id']}/void", device=device)
    assert voided["status"] == "voided"

    # Cancel while the machine waits.
    monkeypatch.setattr(Simulator, "DELAY", timedelta(minutes=5))
    wait = await _call(client, "POST", cashier, "register/card-payments", {"amount": "3.00"}, 201, device)
    await _call(client, "POST", cashier, "register/card-payments", {"amount": "4.00"}, 409, device)  # busy
    gone = await _call(client, "POST", cashier, f"register/card-payments/{wait['id']}/cancel", device=device)
    assert gone["status"] == "cancelled"

    # Valor isn't switched on yet: a clear message, not a charge.
    await _call(client, "PUT", owner, f"card-terminals/{sim['id']}", machine | {"register_id": None}, 200)
    await _call(
        client,
        "PUT",
        owner,
        f"card-terminals/{v['id']}",
        valor | {"register_id": front["id"], "settings": {"channel_id": "ABC", "epi": "2319916801"}},
        200,
    )
    await _call(client, "POST", cashier, "register/card-payments", {"amount": "5"}, 503, device)
    await _call(client, "DELETE", owner, f"card-terminals/{v['id']}", code=204)
