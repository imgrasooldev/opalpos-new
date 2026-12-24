"""A device becomes a register with its activation code alone; staff then log in with their PIN."""

from typing import Any

from httpx import AsyncClient, Response

from tests.test_admin import admin_headers
from tests.test_auth import register
from tests.test_registers import _call
from tests.test_team import add, bearer, me, roles_by_name

API = "/api/v1"


async def activate(client: AsyncClient, code: str, **extra: str) -> Response:
    return await client.post(f"{API}/registers/activate", json={"code": code, **extra})


async def pin_in(client: AsyncClient, device: str, pin: str) -> Response:
    return await client.post(
        f"{API}/auth/device-pin", json={"pin": pin}, headers={"X-Register-Token": device}
    )


async def shop(client: AsyncClient) -> tuple[dict[str, str], dict[str, Any], dict[str, Any]]:
    """The owner, the main location, and its new register (with its code)."""
    owner = await register(client)
    main = (await _call(client, "GET", owner, "branches"))[0]
    made = await _call(client, "POST", owner, "registers", {"name": "Front", "branch_id": main["id"]}, 201)
    return owner, main, made


async def test_code_then_pin_without_any_password(client: AsyncClient) -> None:
    owner, main, front = await shop(client)
    uptown = await _call(client, "POST", owner, "branches", {"name": "Uptown"}, 201)
    roles = await roles_by_name(client, owner)
    cashier = roles["Cashier"]["id"]
    await add(client, owner, username="sam", name="Sam", role_id=cashier, pin="1111", branch_ids=[main["id"]])
    await add(
        client, owner, username="kim", name="Kim", role_id=cashier, pin="2222", branch_ids=[uptown["id"]]
    )
    my_id = (await me(client, owner))["id"]
    mine = await client.patch(f"{API}/team/users/{my_id}", json={"pin": "7777"}, headers=bearer(owner))
    assert mine.status_code == 200, mine.text

    # Another store's address refuses the code, and it still works at the right one.
    assert (await activate(client, front["pair_code"], store="other-shop")).status_code == 400
    done = await activate(client, front["pair_code"])
    assert done.status_code == 200, done.text
    device = done.json()["device_token"]
    assert done.json()["register_name"] == "Front" and done.json()["branch_name"] == main["name"]
    assert (await activate(client, front["pair_code"])).status_code == 400  # works once
    info = await client.get(f"{API}/registers/device", headers={"X-Register-Token": device})
    assert info.json()["register_name"] == "Front" and "device_token" not in info.json()
    assert (await client.get(f"{API}/registers/device")).status_code == 409
    bell = (await _call(client, "GET", owner, "notifications"))["items"]
    assert any("Front was set up on a device" in n["title"] for n in bell)

    # Sam works here. Kim works uptown, and the owner needs the password: both are refused.
    sam = (await pin_in(client, device, "1111")).json()
    seen = await me(client, sam)
    assert seen["username"] == "sam" and seen["device_register"] == "Front" and seen["device_admin"] is None
    await _call(client, "POST", sam, "register/drawer/start", {"opening_cash": "100"}, 200, device)
    for wrong in ("2222", "7777", "0000"):
        assert (await pin_in(client, device, wrong)).status_code == 400
    assert (await pin_in(client, "x" * 40, "1111")).status_code == 409

    # The session refreshes, and ends at once when the device is unpaired.
    fresh = await client.post(f"{API}/auth/refresh", json={"refresh_token": sam["refresh_token"]})
    assert (await me(client, fresh.json()))["device_register"] == "Front"
    await _call(client, "POST", owner, f"registers/{front['id']}/unpair")
    ended = await client.get(f"{API}/auth/me", headers=bearer(fresh.json()))
    assert ended.status_code == 401 and ended.json()["error"]["code"] == "device_unpaired"
    again = await client.post(f"{API}/auth/refresh", json={"refresh_token": fresh.json()["refresh_token"]})
    assert again.status_code == 401
    assert (await pin_in(client, device, "1111")).status_code == 409


async def test_manager_adds_a_cashier_who_switches_in(client: AsyncClient) -> None:
    owner, main, front = await shop(client)
    roles = await roles_by_name(client, owner)
    await add(
        client,
        owner,
        username="mia",
        name="Mia",
        role_id=roles["Manager"]["id"],
        password="manager-pass-1",
        pin="8888",
    )
    login = await client.post(f"{API}/auth/login", json={"login": "mia", "password": "manager-pass-1"})
    mia = login.json()
    await add(
        client,
        mia,
        username="sam",
        name="Sam",
        role_id=roles["Cashier"]["id"],
        pin="1111",
        branch_ids=[main["id"]],
    )
    device = (await activate(client, front["pair_code"])).json()["device_token"]
    manager = (await pin_in(client, device, "8888")).json()

    # "Switch user" on the register goes by the register, not by who is in now. More than 15 good
    # PINs in a day are fine: only wrong ones count.
    who = manager
    for _ in range(10):
        for pin, name in (("1111", "sam"), ("8888", "mia")):
            switched = await client.post(f"{API}/auth/pin", json={"pin": pin}, headers=bearer(who))
            assert switched.status_code == 200, switched.text
            who = switched.json()
            assert (await me(client, who))["username"] == name
    # A 4-digit PIN is not her password: two-step login can't be changed with it.
    assert (await client.post(f"{API}/auth/two-step/setup", headers=bearer(who))).status_code == 403

    for _ in range(5):
        assert (await pin_in(client, device, "0000")).status_code == 400
    assert (await pin_in(client, device, "1111")).status_code == 429


async def test_good_pins_never_lock_a_device_opened_with_a_password(client: AsyncClient) -> None:
    owner, _, _ = await shop(client)
    roles = await roles_by_name(client, owner)
    await add(client, owner, username="sam", name="Sam", role_id=roles["Cashier"]["id"], pin="1111")
    for _ in range(20):
        good = await client.post(f"{API}/auth/pin", json={"pin": "1111"}, headers=bearer(owner))
        assert good.status_code == 200, good.text


async def test_guessing_activation_codes_is_locked(client: AsyncClient) -> None:
    _, _, front = await shop(client)
    for _ in range(10):
        assert (await activate(client, "ZZZZ-ZZZZ")).status_code == 400
    assert (await activate(client, front["pair_code"])).status_code == 429


async def test_a_shop_resets_its_locked_register(client: AsyncClient) -> None:
    owner, _, front = await shop(client)
    roles = await roles_by_name(client, owner)
    await add(client, owner, username="sam", name="Sam", role_id=roles["Cashier"]["id"], pin="1111")
    sam = (await client.post(f"{API}/auth/pin", json={"pin": "1111"}, headers=bearer(owner))).json()

    async def row() -> dict[str, Any]:
        found: dict[str, Any] = (await _call(client, "GET", owner, "registers"))[0]
        return found

    # Wrong codes: the address is locked. A cashier can't reset it, the owner can, but not without end.
    unlock = f"registers/{front['id']}/unlock"
    for _ in range(3):
        for _ in range(11):
            last = await activate(client, "ZZZZ-ZZZZ")
        assert last.status_code == 429 and (await row())["locked_until"]
        await _call(client, "POST", sam, unlock, code=403)
        await _call(client, "POST", owner, unlock)
        assert (await row())["locked_until"] is None
    done = await activate(client, front["pair_code"])
    assert done.status_code == 200, done.text
    for _ in range(11):
        last = await activate(client, "ZZZZ-ZZZZ")
    assert last.status_code == 429
    await _call(client, "POST", owner, unlock, code=429)

    # Wrong PINs: the register is locked. Another shop can't reset it.
    device = done.json()["device_token"]
    for _ in range(6):
        wrong = await pin_in(client, device, "0000")
    assert wrong.status_code == 429 and (await row())["locked_until"]
    other = await register(
        client, email="other@example.com", business_name="Other Shop", username="other", phone="+12025550188"
    )
    await _call(client, "POST", other, unlock, code=404)
    # PINs are free again even when this address has no activation resets left.
    await _call(client, "POST", owner, unlock, code=429)
    assert (await row())["locked_until"] is None
    assert (await pin_in(client, device, "1111")).status_code == 200


async def test_the_platform_resets_registers_and_addresses(client: AsyncClient) -> None:
    owner, _, front = await shop(client)
    roles = await roles_by_name(client, owner)
    await add(client, owner, username="sam", name="Sam", role_id=roles["Cashier"]["id"], pin="1111")
    device = (await activate(client, front["pair_code"])).json()["device_token"]
    for _ in range(6):
        await pin_in(client, device, "0000")
    for _ in range(11):
        await activate(client, "ZZZZ-ZZZZ")
    admin = await admin_headers(client)

    async def page() -> dict[str, Any]:
        found: dict[str, Any] = (await client.get(f"{API}/admin/devices", headers=admin)).json()
        return found

    seen = await page()
    assert seen["items"][0]["locked_until"] and len(seen["locked_addresses"]) == 1
    address = seen["locked_addresses"][0]["address"]
    unlock = f"{API}/admin/devices/{front['id']}/unlock"
    assert (await client.post(unlock, headers=bearer(owner))).status_code == 401
    assert (await client.post(unlock, headers=admin)).status_code == 200
    freed = await client.post(f"{API}/admin/devices/unlock-address", json={"address": address}, headers=admin)
    assert freed.status_code == 200, freed.text
    after = await page()
    assert after["items"][0]["locked_until"] is None and after["locked_addresses"] == []
    assert (await pin_in(client, device, "1111")).status_code == 200
    assert (await activate(client, "ZZZZ-ZZZZ")).status_code == 400
    log = (await client.get(f"{API}/admin/audit-log", headers=admin)).text
    assert "register.unlock" in log and "activation.unlock" in log
