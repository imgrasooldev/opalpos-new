import pyotp
from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_auth import REGISTER, register
from tests.test_business import add_user, bearer

API = "/api/v1"


async def _turn_on(client: AsyncClient, tokens: dict[str, str]) -> tuple[pyotp.TOTP, list[str]]:
    setup = await client.post(f"{API}/auth/two-step/setup", headers=bearer(tokens))
    assert setup.status_code == 200, setup.text
    assert setup.json()["qr_svg"].startswith("<")
    totp = pyotp.TOTP(setup.json()["secret"])
    wrong = await client.post(f"{API}/auth/two-step/enable", json={"code": "000000"}, headers=bearer(tokens))
    assert wrong.status_code == 401
    on = await client.post(f"{API}/auth/two-step/enable", json={"code": totp.now()}, headers=bearer(tokens))
    assert on.status_code == 200, on.text
    return totp, on.json()["codes"]


async def test_owner_two_step_login(client: AsyncClient) -> None:
    owner = await register(client)
    me = (await client.get(f"{API}/auth/me", headers=bearer(owner))).json()
    assert me["two_step"] is False and me["password_login"] is True
    totp, codes = await _turn_on(client, owner)
    assert len(codes) == 8
    me = (await client.get(f"{API}/auth/me", headers=bearer(owner))).json()
    assert me["two_step"] is True and me["recovery_codes_left"] == 8

    # The password alone no longer gives tokens.
    login = {"login": REGISTER["username"], "password": REGISTER["password"]}
    first = await client.post(f"{API}/auth/login", json=login)
    assert first.status_code == 200
    assert first.json()["two_step_required"] is True and "access_token" not in first.json()
    ticket = first.json()["two_step_token"]
    bad = await client.post(f"{API}/auth/login/code", json={"two_step_token": ticket, "code": "123456"})
    assert bad.status_code == 401
    forged = await client.post(f"{API}/auth/login/code", json={"two_step_token": "x.y.z", "code": totp.now()})
    assert forged.json()["error"]["code"] == "two_step_expired"
    good = await client.post(f"{API}/auth/login/code", json={"two_step_token": ticket, "code": totp.now()})
    assert good.status_code == 200 and good.json()["access_token"]

    # A recovery code works once.
    ticket = (await client.post(f"{API}/auth/login", json=login)).json()["two_step_token"]
    used = await client.post(f"{API}/auth/login/code", json={"two_step_token": ticket, "code": codes[0]})
    assert used.status_code == 200
    again = await client.post(f"{API}/auth/login/code", json={"two_step_token": ticket, "code": codes[0]})
    assert again.status_code == 401

    # Turning it off needs the password and a code.
    off = await client.post(
        f"{API}/auth/two-step/disable", json={"password": "nope", "code": totp.now()}, headers=bearer(owner)
    )
    assert off.status_code == 400
    off = await client.post(
        f"{API}/auth/two-step/disable",
        json={"password": REGISTER["password"], "code": codes[1]},
        headers=bearer(owner),
    )
    assert off.status_code == 204
    plain = await client.post(f"{API}/auth/login", json=login)
    assert plain.json()["access_token"]


async def test_owner_resets_a_managers_two_step(client: AsyncClient) -> None:
    owner = await register(client)
    manager = await add_user(client, owner, Role.Manager)
    await _turn_on(client, manager)
    users = (await client.get(f"{API}/team/users", headers=bearer(owner))).json()
    row = next(u for u in users if u["username"] == "manager.one")
    owner_row = next(u for u in users if u["is_owner"])
    assert row["two_step"] is True

    # A cashier (PIN only) has no two-step login; the owner can't be reset from the shop.
    cashier = await add_user(client, owner, Role.Cashier)
    pin_only = await client.post(f"{API}/auth/two-step/setup", headers=bearer(cashier))
    assert pin_only.status_code == 403
    no = await client.post(f"{API}/team/users/{owner_row['id']}/reset-two-step", headers=bearer(owner))
    assert no.status_code == 403

    reset = await client.post(f"{API}/team/users/{row['id']}/reset-two-step", headers=bearer(owner))
    assert reset.status_code == 200 and reset.json()["two_step"] is False
    # Signed out everywhere, and the password alone works again.
    assert (await client.get(f"{API}/auth/me", headers=bearer(manager))).status_code == 401
    login = await client.post(f"{API}/auth/login", json={"login": "manager.one", "password": "staff-pass-1"})
    assert login.json()["access_token"]
