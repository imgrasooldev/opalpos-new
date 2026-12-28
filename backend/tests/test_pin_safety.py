"""Finding out, guessing and outliving a PIN; and opening a register that wrong PINs locked."""

from typing import Any

from httpx import AsyncClient
from sqlalchemy import delete, update

from app.core import throttle
from app.core.database import SessionLocal
from app.modules.auth.models import AuthThrottle
from tests.test_admin import admin_headers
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


async def test_switching_back_with_a_pin_is_not_a_password_log_in(client: AsyncClient) -> None:
    """The owner opened a browser with their password; whoever knows the PIN gets the counter only."""
    s = await staffed(client)
    owner = s["owner"]
    my_id = (await me(client, owner))["id"]
    await _call(client, "PATCH", owner, f"team/users/{my_id}", {"pin": "7777"})
    owner = (await client.post(f"{API}/auth/refresh", json={"refresh_token": owner["refresh_token"]})).json()

    async def switch(who: dict[str, str], pin: str) -> dict[str, str]:
        answer = await client.post(f"{API}/auth/pin", json={"pin": pin}, headers=bearer(who))
        assert answer.status_code == 200, answer.text
        tokens: dict[str, str] = answer.json()
        return tokens

    back = await switch(await switch(owner, "1111"), "7777")
    back = (await client.post(f"{API}/auth/refresh", json={"refresh_token": back["refresh_token"]})).json()
    seen = await me(client, back)
    assert seen["role"] == "owner" and "sales.sell" in seen["permissions"]
    assert "settings.edit" not in seen["permissions"]
    for method, path, body in (
        ("PATCH", f"team/users/{my_id}", {"password": "stolen-pass-1"}),
        ("PATCH", "business", {"name": "Mine now"}),
        ("GET", "business/export", None),
        ("GET", "customers/export", None),
    ):
        answer = await client.request(method, f"{API}/{path}", json=body, headers=bearer(back))
        assert answer.status_code == 403, (path, answer.text)
    # Others still switch in from there, and the password log-in is as before.
    assert (await me(client, await switch(back, "1111")))["username"] == "sam"
    assert "settings.edit" in (await me(client, owner))["permissions"]


async def test_the_customer_list_needs_a_password_log_in(client: AsyncClient) -> None:
    s = await staffed(client)
    at_counter = (await pin_in(client, s["device"], "8888")).json()
    refused = await client.get(f"{API}/customers/export", headers=bearer(at_counter))
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "own_login"
    assert (await client.get(f"{API}/customers", headers=bearer(at_counter))).status_code == 200
    own = await client.get(f"{API}/customers/export", headers=bearer(await mia_in(client)))
    assert own.status_code == 200


async def test_pairing_while_logged_in_is_limited_and_told(client: AsyncClient) -> None:
    s = await staffed(client)
    mia = await mia_in(client)
    body = {"name": "Back", "branch_id": s["main"]["id"]}
    back = await _call(client, "POST", s["owner"], "registers", body, 201)
    await _call(client, "POST", mia, "registers/pair", {"code": back["pair_code"]})
    bell = (await _call(client, "GET", s["owner"], "notifications"))["items"]
    told = next(n for n in bell if n["title"] == "Back was set up on a device")
    assert "by Mia" in told["body"]
    for _ in range(10):
        await _call(client, "POST", mia, "registers/pair", {"code": "0000-0000"}, 400)
    await _call(client, "POST", mia, "registers/pair", {"code": "0000-0000"}, 429)


async def test_many_addresses_guessing_codes_get_fewer_tries(client: AsyncClient) -> None:
    _, _, front = await shop(client)
    admin = await admin_headers(client)
    async with SessionLocal() as session:
        await throttle.attempt(session, throttle.ACTIVATE_ALL, "all")
        await session.execute(
            update(AuthThrottle)
            .where(AuthThrottle.key == "activate-all:all")
            .values(hits=throttle.ACTIVATE_ALL.tries)
        )
        await session.commit()
    assert (await activate(client, "0000-0000")).status_code == 400  # one too many: the team is told
    bell = (await client.get(f"{API}/admin/notifications", headers=admin)).json()
    assert any("guessing activation codes" in n["title"] for n in bell["items"])

    # Someone with a real code still gets in, and it costs them nothing.
    assert (await activate(client, front["pair_code"])).status_code == 200
    for _ in range(2):
        assert (await activate(client, "0000-0000")).status_code == 400
    assert (await activate(client, "0000-0000")).status_code == 429


def test_an_ipv6_customer_counts_as_one_address() -> None:
    assert throttle.network_of("2001:db8:1:2::5") == throttle.network_of("2001:db8:1:2:ffff::9")
    assert throttle.network_of("2001:db8:1:3::5") != throttle.network_of("2001:db8:1:2::5")
    assert throttle.network_of("203.0.113.7") == "203.0.113.7" and throttle.network_of("testclient")


async def test_a_register_with_only_card_sales_cannot_be_deleted(client: AsyncClient) -> None:
    s = await staffed(client)
    product = {"name": "Lighter", "age_restricted": False, "tax_ids": [], "variants": [{"price": "2.00"}]}
    made = await _call(client, "POST", s["owner"], "products", product, 201)
    sam = (await pin_in(client, s["device"], "1111")).json()
    sale = {
        "lines": [{"variant_id": made["variants"][0]["id"], "quantity": "1"}],
        "payments": [{"method": "card", "amount": "2.00"}],
    }
    await _call(client, "POST", sam, "register/sales", sale, 201, s["device"])
    path = f"registers/{s['front']['id']}"
    await _call(client, "PATCH", s["owner"], path, {"is_active": False})
    kept = await client.delete(f"{API}/{path}", headers=bearer(s["owner"]))
    assert kept.status_code == 409 and kept.json()["error"]["code"] == "has_history"
