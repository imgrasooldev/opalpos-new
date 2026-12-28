"""A device becomes a register with its activation code alone; staff then log in with their PIN."""

from typing import Any

from httpx import AsyncClient, Response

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

    # Sam works here. Kim works uptown, so her PIN is refused.
    sam = (await pin_in(client, device, "1111")).json()
    seen = await me(client, sam)
    assert seen["username"] == "sam" and seen["device_register"] == "Front" and seen["device_admin"] is None
    await _call(client, "POST", sam, "register/drawer/start", {"opening_cash": "100"}, 200, device)
    for wrong in ("2222", "0000"):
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


async def test_owner_pin_opens_the_counter_not_the_shop(client: AsyncClient) -> None:
    owner, main, front = await shop(client)
    my_id = (await me(client, owner))["id"]
    mine = await client.patch(f"{API}/team/users/{my_id}", json={"pin": "7777"}, headers=bearer(owner))
    assert mine.status_code == 200, mine.text
    device = (await activate(client, front["pair_code"])).json()["device_token"]
    here = (await pin_in(client, device, "7777")).json()
    seen = await me(client, here)
    assert seen["role"] == "owner" and "sales.sell" in seen["permissions"]
    assert not {"users.edit", "settings.edit", "billing.view", "registers.edit"} & set(seen["permissions"])
    await _call(client, "POST", here, "register/drawer/start", {"opening_cash": "100"}, 200, device)
    await _call(client, "POST", here, "register/drawer/end", {"counted_cash": "100"}, 200, device)

    # Whoever saw the PIN can't take the shop over with it, also not after a refresh or a PIN switch.
    fresh = (await client.post(f"{API}/auth/refresh", json={"refresh_token": here["refresh_token"]})).json()
    switched = (await client.post(f"{API}/auth/pin", json={"pin": "7777"}, headers=bearer(fresh))).json()
    for who in (fresh, switched):
        for method, path, body in (
            ("PATCH", f"team/users/{my_id}", {"password": "new-secret-1"}),
            ("PATCH", f"team/users/{my_id}", {"email": "other@example.com"}),
            ("PATCH", f"registers/{front['id']}", {"is_active": False}),
            ("PATCH", "business", {"name": "Mine now"}),
            ("PUT", "addons/rewards", {"on": True}),
            ("POST", "auth/two-step/setup", None),
            ("GET", "business/export", None),
            ("GET", "customers/export", None),
            ("GET", "subscription/invoices", None),
        ):
            answer = await client.request(method, f"{API}/{path}", json=body, headers=bearer(who))
            assert answer.status_code == 403, (path, answer.text)

    # With the password everything still works.
    assert "settings.edit" in (await me(client, owner))["permissions"]
    await _call(client, "PATCH", owner, f"registers/{front['id']}", {"name": main["name"]})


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


async def test_a_manager_pin_gives_no_way_to_a_password(client: AsyncClient) -> None:
    owner, _, front = await shop(client)
    roles = await roles_by_name(client, owner)
    manager, cashier = roles["Manager"]["id"], roles["Cashier"]["id"]
    everything = [*roles["Manager"]["permissions"], "users.edit", "roles.view", "roles.edit"]  # type: ignore[misc]
    await _call(client, "PATCH", owner, f"team/roles/{manager}", {"permissions": everything})
    login = {"role_id": manager, "password": "manager-pass-1"}
    mia = await add(client, owner, username="mia", name="Mia", pin="8888", email="mia@example.com", **login)
    lee = await add(client, owner, username="lee", name="Lee", pin="9999", **login)
    sam = await add(client, owner, username="sam", name="Sam", pin="1111", role_id=cashier)
    device = (await activate(client, front["pair_code"])).json()["device_token"]
    at_counter = (await pin_in(client, device, "8888")).json()
    # The same on a browser the owner opened with a password.
    switched = (await client.post(f"{API}/auth/pin", json={"pin": "8888"}, headers=bearer(owner))).json()

    secret = {"password": "stolen-pass-1"}
    for who in (at_counter, switched):
        for method, path, body in (
            ("PATCH", f"team/users/{mia['id']}", secret),
            ("PATCH", f"team/users/{mia['id']}", {"email": "thief@example.com"}),
            ("PATCH", f"team/users/{mia['id']}", {"email": None}),
            ("PATCH", f"team/users/{lee['id']}", secret),
            ("PATCH", f"team/users/{lee['id']}", {"email": "thief@example.com"}),
            ("PATCH", f"team/users/{sam['id']}", secret),
            ("PATCH", f"team/users/{sam['id']}", {"role_id": manager}),
            ("PATCH", f"team/roles/{cashier}", {"pin_login": False}),
            ("POST", f"team/users/{lee['id']}/reset-two-step", None),
            ("POST", "team/users", {"username": "new", "name": "New", "pin": "3333", **login}),
        ):
            answer = await client.request(method, f"{API}/{path}", json=body, headers=bearer(who))
            assert answer.status_code == 403, (path, body, answer.text)
            assert answer.json()["error"]["code"] == "own_login", (path, body)

    # What a manager does at the counter still works, and saving a form with the same email is fine.
    same = {"name": "Mia B", "email": "Mia@example.com", "phone": None, "role_id": manager}
    await _call(client, "PATCH", at_counter, f"team/users/{mia['id']}", same)
    await _call(
        client, "PATCH", at_counter, f"team/users/{sam['id']}", {"email": "sam@example.com", "pin": "1212"}
    )
    await add(client, at_counter, username="kim", name="Kim", role_id=cashier, pin="2222")

    # With her own password she changes it.
    own = await client.post(f"{API}/auth/login", json={"login": "mia", "password": "manager-pass-1"})
    await _call(client, "PATCH", own.json(), f"team/users/{mia['id']}", {"password": "manager-pass-2"})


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
