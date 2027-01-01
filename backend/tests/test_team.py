"""User management: the shop's own roles, its people, and the 4-digit PIN switch."""

from httpx import AsyncClient

from tests.test_auth import register
from tests.test_business import bearer


async def roles_by_name(client: AsyncClient, tokens: dict[str, str]) -> dict[str, dict[str, object]]:
    response = await client.get("/api/v1/team/roles", headers=bearer(tokens))
    assert response.status_code == 200, response.text
    return {r["name"]: r for r in response.json()}


async def add(client: AsyncClient, tokens: dict[str, str], **body: object) -> dict[str, object]:
    response = await client.post("/api/v1/team/users", json=body, headers=bearer(tokens))
    assert response.status_code == 201, response.text
    row: dict[str, object] = response.json()
    return row


async def pin(client: AsyncClient, tokens: dict[str, str], code: str) -> dict[str, str]:
    response = await client.post("/api/v1/auth/pin", json={"pin": code}, headers=bearer(tokens))
    assert response.status_code == 200, response.text
    body: dict[str, str] = response.json()
    return body


async def me(client: AsyncClient, tokens: dict[str, str]) -> dict[str, object]:
    body: dict[str, object] = (await client.get("/api/v1/auth/me", headers=bearer(tokens))).json()
    return body


async def test_users_list_with_role_commission_and_assigned_admins(client: AsyncClient) -> None:
    owner = await register(client)
    roles = await roles_by_name(client, owner)
    assert set(roles) == {"Manager", "Cashier"}
    assert roles["Cashier"]["pin_login"] is True

    manager = await add(
        client,
        owner,
        username="mia",
        name="Mia Lee",
        email="mia@example.com",
        role_id=roles["Manager"]["id"],
        password="manager-pass-1",
        pin="8888",
    )
    cashier = await add(
        client,
        owner,
        username="sam",
        name="Sam Cole",
        role_id=roles["Cashier"]["id"],
        pin="1111",
        commission_percent="2.5",
        admin_ids=[manager["id"]],
    )
    assert cashier["role_name"] == "Cashier"
    assert cashier["has_pin"] is True
    assert cashier["admins"] == [{"id": manager["id"], "name": "Mia Lee"}]

    rows = (await client.get("/api/v1/team/users", headers=bearer(owner))).json()
    assert [r["username"] for r in rows] == ["owner.one", "mia", "sam"]
    assert rows[0]["role_name"] == "Owner" and rows[0]["is_owner"] is True
    assert rows[2]["commission_percent"] == "2.50"

    admins = (await client.get("/api/v1/team/admins", headers=bearer(owner))).json()
    assert {a["name"] for a in admins} == {"Owner One", "Mia Lee"}  # the cashier logs in with a PIN

    # PIN role needs a PIN, password role needs a password, and PINs are unique in the shop.
    for body, code in (
        ({"username": "nopin", "name": "X", "role_id": roles["Cashier"]["id"]}, "pin_required"),
        (
            {"username": "nopass", "name": "X", "role_id": roles["Manager"]["id"], "pin": "3333"},
            "password_required",
        ),
        # Password people need a PIN too, to switch in on a shop device.
        (
            {
                "username": "nopin2",
                "name": "X",
                "role_id": roles["Manager"]["id"],
                "password": "manager-pass-2",
            },
            "pin_required",
        ),
        ({"username": "same", "name": "X", "role_id": roles["Cashier"]["id"], "pin": "1111"}, "pin_taken"),
        (
            {"username": "sam", "name": "X", "role_id": roles["Cashier"]["id"], "pin": "2222"},
            "username_taken",
        ),
    ):
        response = await client.post("/api/v1/team/users", json=body, headers=bearer(owner))
        assert response.json()["error"]["code"] == code, body

    # Only the owner's PIN can be removed; everyone else keeps one.
    removed = await client.patch(
        f"/api/v1/team/users/{manager['id']}", json={"remove_pin": True}, headers=bearer(owner)
    )
    assert removed.json()["error"]["code"] == "pin_required"


async def test_pin_switch_on_a_device(client: AsyncClient) -> None:
    owner = await register(client)
    roles = await roles_by_name(client, owner)
    manager_row = await add(
        client,
        owner,
        username="mia",
        name="Mia Lee",
        role_id=roles["Manager"]["id"],
        password="manager-pass-1",
        pin="9999",
    )
    await add(
        client,
        owner,
        username="sam",
        name="Sam",
        role_id=roles["Cashier"]["id"],
        pin="1111",
        admin_ids=[manager_row["id"]],
    )
    await add(client, owner, username="kim", name="Kim", role_id=roles["Cashier"]["id"], pin="2222")

    # A PIN person can't log in with a password.
    refused = await client.post("/api/v1/auth/login", json={"login": "sam", "password": "anything-1"})
    assert refused.status_code in (401, 403)

    # On the manager's device: Sam (assigned) can come in, Kim (not assigned) can't.
    manager = (
        await client.post("/api/v1/auth/login", json={"login": "mia", "password": "manager-pass-1"})
    ).json()
    sam = await pin(client, manager, "1111")
    sam_me = await me(client, sam)
    assert sam_me["username"] == "sam"
    assert sam_me["device_admin"] == "Mia Lee"
    assert sam_me["permissions"] == [
        "sales.sell",
        "products.view",
        "inventory.view",
        "customers.view",
        "customers.add",
        "drawer.use",
    ]
    kim = await client.post("/api/v1/auth/pin", json={"pin": "2222"}, headers=bearer(sam))
    assert kim.status_code == 400

    # The manager types her own PIN to come back: still a PIN log-in, not her password.
    back = await pin(client, sam, "9999")
    back_me = await me(client, back)
    assert back_me["username"] == "mia" and back_me["device_admin"] == "Mia Lee"

    # The owner's device can let any PIN person in; the switch survives a token refresh.
    kim_tokens = await pin(client, owner, "2222")
    refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": kim_tokens["refresh_token"]})
    assert (await me(client, refreshed.json()))["device_admin"] == "Owner One"
    # So does a second request that raced with that refresh.
    raced = await client.post("/api/v1/auth/refresh", json={"refresh_token": kim_tokens["refresh_token"]})
    assert raced.json()["refresh_token"] == refreshed.json()["refresh_token"]
    assert (await me(client, raced.json()))["device_admin"] == "Owner One"

    # Five wrong PINs lock the device's PIN pad.
    for _ in range(5):
        wrong = await client.post("/api/v1/auth/pin", json={"pin": "0000"}, headers=bearer(manager))
        assert wrong.status_code == 400
    locked = await client.post("/api/v1/auth/pin", json={"pin": "1111"}, headers=bearer(manager))
    assert locked.status_code == 429


async def test_make_a_user_inactive_and_active_again(client: AsyncClient) -> None:
    owner = await register(client)
    roles = await roles_by_name(client, owner)
    manager_row = await add(
        client,
        owner,
        username="mia",
        name="Mia",
        role_id=roles["Manager"]["id"],
        password="manager-pass-1",
        pin="8888",
    )
    cashier_row = await add(
        client, owner, username="sam", name="Sam", role_id=roles["Cashier"]["id"], pin="1111"
    )
    manager = (
        await client.post("/api/v1/auth/login", json={"login": "mia", "password": "manager-pass-1"})
    ).json()
    sam = await pin(client, owner, "1111")

    async def set_active(user_id: object, active: bool) -> None:
        response = await client.patch(
            f"/api/v1/team/users/{user_id}", json={"is_active": active}, headers=bearer(owner)
        )
        assert response.status_code == 200, response.text
        assert response.json()["is_active"] is active

    # Inactive: signed out at once, no password login, no PIN, but still listed.
    await set_active(manager_row["id"], False)
    await set_active(cashier_row["id"], False)
    assert (await client.get("/api/v1/auth/me", headers=bearer(manager))).status_code == 401
    assert (await client.get("/api/v1/auth/me", headers=bearer(sam))).status_code == 401
    refresh = await client.post("/api/v1/auth/refresh", json={"refresh_token": manager["refresh_token"]})
    assert refresh.status_code == 401
    login = await client.post("/api/v1/auth/login", json={"login": "mia", "password": "manager-pass-1"})
    assert login.status_code == 401
    assert (
        await client.post("/api/v1/auth/pin", json={"pin": "1111"}, headers=bearer(owner))
    ).status_code == 400
    rows = (await client.get("/api/v1/team/users", headers=bearer(owner))).json()
    assert {r["username"]: r["is_active"] for r in rows} == {"owner.one": True, "mia": False, "sam": False}

    # Active again: they can log in and use their PIN as before.
    await set_active(manager_row["id"], True)
    await set_active(cashier_row["id"], True)
    login = await client.post("/api/v1/auth/login", json={"login": "mia", "password": "manager-pass-1"})
    assert login.status_code == 200
    assert (await me(client, await pin(client, owner, "1111")))["username"] == "sam"

    # Nobody can turn off the owner or their own account.
    owner_id = rows[0]["id"]
    off_owner = await client.patch(
        f"/api/v1/team/users/{owner_id}", json={"is_active": False}, headers=bearer(owner)
    )
    assert off_owner.status_code == 403
    await client.patch(
        f"/api/v1/team/roles/{roles['Manager']['id']}",
        json={"permissions": ["users.view", "users.edit"]},
        headers=bearer(owner),
    )
    mia = login.json()
    off_self = await client.patch(
        f"/api/v1/team/users/{manager_row['id']}", json={"is_active": False}, headers=bearer(mia)
    )
    assert off_self.status_code == 403


async def test_roles_and_permissions(client: AsyncClient) -> None:
    owner = await register(client)
    roles = await roles_by_name(client, owner)

    supervisor = await client.post(
        "/api/v1/team/roles",
        json={
            "name": "Supervisor",
            # Cashiers can see items, stock and customers and use the drawer,
            # so whoever adds a cashier needs these too.
            "permissions": [
                "sales.sell",
                "users.view",
                "users.add",
                "roles.view",
                "roles.add",
                "products.view",
                "inventory.view",
                "customers.view",
                "customers.add",
                "drawer.use",
            ],
        },
        headers=bearer(owner),
    )
    assert supervisor.status_code == 201, supervisor.text
    bad = await client.post(
        "/api/v1/team/roles", json={"name": "X", "permissions": ["nope.view"]}, headers=bearer(owner)
    )
    assert bad.status_code == 422
    duplicate = await client.post("/api/v1/team/roles", json={"name": "cashier"}, headers=bearer(owner))
    assert duplicate.status_code == 409

    await add(
        client,
        owner,
        username="sue",
        name="Sue",
        role_id=supervisor.json()["id"],
        password="super-pass-1",
        pin="6666",
    )
    sue = (await client.post("/api/v1/auth/login", json={"login": "sue", "password": "super-pass-1"})).json()
    assert set((await me(client, sue))["permissions"]) == {
        "sales.sell",
        "users.view",
        "users.add",
        "roles.view",
        "roles.add",
        "products.view",
        "inventory.view",
        "customers.view",
        "customers.add",
        "drawer.use",
    }

    # Sue can add a cashier, but can't make a role or a person with more power than she has.
    cashier = await add(client, sue, username="sam", name="Sam", role_id=roles["Cashier"]["id"], pin="1111")
    stronger = await client.post(
        "/api/v1/team/roles", json={"name": "Boss", "permissions": ["users.delete"]}, headers=bearer(sue)
    )
    assert stronger.status_code == 403
    as_manager = await client.post(
        "/api/v1/team/users",
        json={
            "username": "max",
            "name": "Max",
            "role_id": roles["Manager"]["id"],
            "password": "manager-pass-1",
        },
        headers=bearer(sue),
    )
    assert as_manager.status_code == 403  # Manager can edit branches; Sue can't
    assert (
        await client.delete(f"/api/v1/team/users/{cashier['id']}", headers=bearer(sue))
    ).status_code == 403

    # A cashier sees no users, and can only change their own name and contact. Their PIN is set for them.
    sam = await pin(client, owner, "1111")
    assert (await client.get("/api/v1/team/users", headers=bearer(sam))).status_code == 403
    own_pin = await client.patch(
        f"/api/v1/team/users/{cashier['id']}", json={"pin": "5555"}, headers=bearer(sam)
    )
    assert own_pin.status_code == 403
    own_name = await client.patch(
        f"/api/v1/team/users/{cashier['id']}", json={"name": "Samuel"}, headers=bearer(sam)
    )
    assert own_name.status_code == 200
    own_commission = await client.patch(
        f"/api/v1/team/users/{cashier['id']}", json={"commission_percent": "50"}, headers=bearer(sam)
    )
    assert own_commission.status_code == 403

    # A role in use can't be deleted; an empty one can.
    assert (
        await client.delete(f"/api/v1/team/roles/{roles['Cashier']['id']}", headers=bearer(owner))
    ).status_code == 409
    assert (
        await client.delete(f"/api/v1/team/users/{cashier['id']}", headers=bearer(owner))
    ).status_code == 200
    assert (
        await client.delete(f"/api/v1/team/roles/{roles['Cashier']['id']}", headers=bearer(owner))
    ).status_code == 200


async def test_owner_is_protected_and_shops_are_separate(client: AsyncClient) -> None:
    owner = await register(client)
    other = await register(
        client,
        business_name="Corner Shop",
        owner_name="Second Owner",
        username="second",
        email="second@example.com",
        phone="2025550110",
    )
    roles = await roles_by_name(client, owner)
    rows = (await client.get("/api/v1/team/users", headers=bearer(owner))).json()
    owner_id = rows[0]["id"]

    assert (await client.delete(f"/api/v1/team/users/{owner_id}", headers=bearer(owner))).status_code == 403
    role_change = await client.patch(
        f"/api/v1/team/users/{owner_id}", json={"role_id": roles["Manager"]["id"]}, headers=bearer(owner)
    )
    assert role_change.status_code == 403
    # The owner can give themself a PIN, to switch back in quickly.
    own_pin = await client.patch(
        f"/api/v1/team/users/{owner_id}", json={"pin": "7777"}, headers=bearer(owner)
    )
    assert own_pin.json()["has_pin"] is True

    # Another shop sees none of this, and can't touch it.
    assert [
        r["username"] for r in (await client.get("/api/v1/team/users", headers=bearer(other))).json()
    ] == ["second"]
    assert (
        await client.patch(f"/api/v1/team/users/{owner_id}", json={"name": "Hacked"}, headers=bearer(other))
    ).status_code == 404
    cross = await client.post(
        "/api/v1/team/users",
        json={"username": "xx1", "name": "X", "role_id": roles["Cashier"]["id"], "pin": "1234"},
        headers=bearer(other),
    )
    assert cross.status_code == 404
    # The same PIN is fine in another shop.
    other_roles = await roles_by_name(client, other)
    await add(client, other, username="yy1", name="Y", role_id=other_roles["Cashier"]["id"], pin="7777")
