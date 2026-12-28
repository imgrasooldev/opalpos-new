"""Finding out, guessing and outliving a PIN; and opening a register that wrong PINs locked."""

from typing import Any

from httpx import AsyncClient
from sqlalchemy import delete, update

from app.core import throttle
from app.core.database import SessionLocal
from app.modules.auth.models import AuthThrottle
from tests.test_register_pin import API, activate, pin_in, shop
from tests.test_registers import _call
from tests.test_team import add, bearer, me, roles_by_name


async def staffed(client: AsyncClient) -> dict[str, Any]:
    """A shop with Mia (manager, 8888), Sam (cashier, 1111) and a register that is set up."""
    owner, main, front = await shop(client)
    roles = await roles_by_name(client, owner)
    manager, cashier = roles["Manager"]["id"], roles["Cashier"]["id"]
    mia = await add(
        client, owner, username="mia", name="Mia", role_id=manager, password="manager-pass-1", pin="8888"
    )
    sam = await add(client, owner, username="sam", name="Sam", role_id=cashier, pin="1111")
    device = (await activate(client, front["pair_code"])).json()["device_token"]
    return {
        "owner": owner,
        "main": main,
        "front": front,
        "mia": mia,
        "sam": sam,
        "device": device,
        "cashier": cashier,
    }


async def mia_in(client: AsyncClient) -> dict[str, str]:
    login = await client.post(f"{API}/auth/login", json={"login": "mia", "password": "manager-pass-1"})
    tokens: dict[str, str] = login.json()
    return tokens


async def end_short_lock() -> None:
    async with SessionLocal() as session:
        await session.execute(delete(AuthThrottle).where(AuthThrottle.key.like("pin:%")))
        await session.commit()


async def test_a_cashier_cannot_find_a_managers_pin_by_changing_their_own(client: AsyncClient) -> None:
    s = await staffed(client)
    sam = (await pin_in(client, s["device"], "1111")).json()
    for pin in ("8888", "4826"):  # the manager's PIN and a free one get the same answer
        tried = await client.patch(
            f"{API}/team/users/{s['sam']['id']}", json={"pin": pin}, headers=bearer(sam)
        )
        assert tried.status_code == 403 and tried.json()["error"]["code"] == "pin_by_manager"
    assert (await pin_in(client, s["device"], "1111")).status_code == 200

    # Adding people tells it too, so a manager can't do it without end. The owner can.
    mia = await mia_in(client)
    async with SessionLocal() as session:
        await throttle.attempt(session, throttle.PIN_SET, str(s["mia"]["id"]))
        await session.execute(
            update(AuthThrottle).where(AuthThrottle.key.like("pin-set:%")).values(hits=throttle.PIN_SET.tries)
        )
        await session.commit()
    new = {"username": "kim", "name": "Kim", "role_id": s["cashier"], "pin": "1111"}
    assert (await client.post(f"{API}/team/users", json=new, headers=bearer(mia))).status_code == 429
    assert (await client.post(f"{API}/team/users", json=new, headers=bearer(s["owner"]))).status_code == 409


async def test_a_new_pin_ends_what_the_old_one_opened(client: AsyncClient) -> None:
    s = await staffed(client)
    mia_id = s["mia"]["id"]
    at_counter = (await pin_in(client, s["device"], "8888")).json()
    own = await mia_in(client)
    # The same PIN again changes nothing.
    await _call(client, "PATCH", own, f"team/users/{mia_id}", {"pin": "8888"})
    assert (await client.get(f"{API}/auth/me", headers=bearer(at_counter))).status_code == 200

    await _call(client, "PATCH", own, f"team/users/{mia_id}", {"pin": "4826"})
    assert (await client.get(f"{API}/auth/me", headers=bearer(at_counter))).status_code == 401
    old = await client.post(f"{API}/auth/refresh", json={"refresh_token": at_counter["refresh_token"]})
    assert old.status_code == 401
    # Her own password log-in goes on (with a fresh token), and the new PIN works.
    fresh = await client.post(f"{API}/auth/refresh", json={"refresh_token": own["refresh_token"]})
    assert (await me(client, fresh.json()))["username"] == "mia"
    assert (await pin_in(client, s["device"], "8888")).status_code == 400
    assert (await pin_in(client, s["device"], "4826")).status_code == 200

    # Changed by the owner: she is out everywhere.
    await _call(client, "PATCH", s["owner"], f"team/users/{mia_id}", {"pin": "5937"})
    gone = await client.post(f"{API}/auth/refresh", json={"refresh_token": fresh.json()["refresh_token"]})
    assert gone.status_code == 401


async def test_a_register_locked_by_wrong_pins_is_opened_on_the_web(client: AsyncClient) -> None:
    s = await staffed(client)
    path = f"registers/{s['front']['id']}/unlock-pins"

    async def lock_for_the_day() -> None:
        for _ in range(3):
            for _ in range(5):
                assert (await pin_in(client, s["device"], "0000")).status_code == 400
            # While the short lock is on, more tries don't use up the day.
            for _ in range(4):
                assert (await pin_in(client, s["device"], "0000")).status_code == 429
            await end_short_lock()
        locked = await pin_in(client, s["device"], "1111")
        assert locked.status_code == 429 and "Settings → Registers" in locked.json()["error"]["message"]

    sam = (await pin_in(client, s["device"], "1111")).json()
    at_counter = (await pin_in(client, s["device"], "8888")).json()
    await lock_for_the_day()
    assert (await pin_in(client, s["device"], "1111")).status_code == 429
    row = (await _call(client, "GET", s["owner"], "registers"))[0]
    assert row["pin_locked_until"]
    bell = (await _call(client, "GET", s["owner"], "notifications"))["items"]
    assert len([n for n in bell if "Front is locked" in n["title"]]) == 1

    # Not with a PIN, and not by a cashier.
    assert (await client.post(f"{API}/{path}", headers=bearer(at_counter))).status_code == 403
    assert (await client.post(f"{API}/{path}", headers=bearer(sam))).status_code == 403
    opened = await _call(client, "POST", await mia_in(client), path)
    assert opened["pin_locked_until"] is None
    assert (await pin_in(client, s["device"], "1111")).status_code == 200

    # A new activation code opens it as well.
    await lock_for_the_day()
    again = await _call(client, "POST", s["owner"], f"registers/{s['front']['id']}/code")
    device = (await activate(client, again["pair_code"])).json()["device_token"]
    assert (await pin_in(client, device, "1111")).status_code == 200


async def test_guessing_the_approval_pin_has_a_day_limit(client: AsyncClient) -> None:
    s = await staffed(client)
    await _call(client, "PUT", s["owner"], "settings/approvals", {"pay_out": True, "pay_out_over": "0"})
    sam = (await pin_in(client, s["device"], "1111")).json()
    await _call(client, "POST", sam, "register/drawer/start", {"opening_cash": "100"}, 200, s["device"])

    async def pay_out(pin: str) -> int:
        answer = await client.post(
            f"{API}/register/drawer/move",
            json={"kind": "pay_out", "amount": "5", "note": "Ice", "approver_pin": pin},
            headers=bearer(sam) | {"X-Register-Token": s["device"]},
        )
        return answer.status_code

    assert await pay_out("8888") == 200
    for _ in range(3):
        assert [await pay_out("0000") for _ in range(5)] == [400] * 5
        await end_short_lock()
    assert await pay_out("8888") == 429
    await end_short_lock()
    assert await pay_out("8888") == 429
    bell = (await _call(client, "GET", s["owner"], "notifications"))["items"]
    assert any("too many wrong manager PINs" in n["title"] for n in bell)
    # Logging in is not affected, and unlocking opens both.
    assert (await pin_in(client, s["device"], "1111")).status_code == 200
    await _call(client, "POST", s["owner"], f"registers/{s['front']['id']}/unlock-pins")
    assert await pay_out("8888") == 200
