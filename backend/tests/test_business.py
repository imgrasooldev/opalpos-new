"""A shop's own business profile and branches, with role checks."""

from httpx import AsyncClient

from app.models import Role
from tests.test_auth import register


def bearer(tokens: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def add_user(client: AsyncClient, owner_tokens: dict[str, str], role: Role) -> dict[str, str]:
    """Add a person with the shop's default Manager (password) or Cashier (PIN) role, and log them in."""
    roles = (await client.get("/api/v1/team/roles", headers=bearer(owner_tokens))).json()
    role_id = next(r["id"] for r in roles if r["name"].lower() == role.value)
    body: dict[str, object] = {
        "username": f"{role.value}.one",
        "name": f"{role.value.title()} One",
        "role_id": role_id,
        "pin": "4321" if role == Role.Cashier else "4322",
    }
    if role != Role.Cashier:
        body["password"] = "staff-pass-1"
    created = await client.post("/api/v1/team/users", json=body, headers=bearer(owner_tokens))
    assert created.status_code == 201, created.text
    if role == Role.Cashier:
        response = await client.post("/api/v1/auth/pin", json={"pin": "4321"}, headers=bearer(owner_tokens))
    else:
        response = await client.post(
            "/api/v1/auth/login", json={"login": f"{role.value}.one", "password": "staff-pass-1"}
        )
    assert response.status_code == 200, response.text
    tokens: dict[str, str] = response.json()
    return tokens


async def test_owner_reads_and_edits_business(client: AsyncClient) -> None:
    tokens = await register(client)
    business = (await client.get("/api/v1/business", headers=bearer(tokens))).json()
    assert business["name"] == "Test Mart"
    assert business["currency"] == "USD"

    edited = await client.patch(
        "/api/v1/business",
        json={"name": "Test Mart Vapes", "timezone": "America/Los_Angeles"},
        headers=bearer(tokens),
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["timezone"] == "America/Los_Angeles"

    bad = await client.patch("/api/v1/business", json={"timezone": "Nowhere/Land"}, headers=bearer(tokens))
    assert bad.status_code == 422


async def test_cashier_cannot_edit_business_or_branches(client: AsyncClient) -> None:
    owner = await register(client)
    cashier = await add_user(client, owner, Role.Cashier)

    assert (await client.get("/api/v1/business", headers=bearer(cashier))).status_code == 200
    assert (
        await client.patch("/api/v1/business", json={"name": "Nope"}, headers=bearer(cashier))
    ).status_code == 403
    created = await client.post("/api/v1/branches", json={"name": "Second"}, headers=bearer(cashier))
    assert created.status_code == 403


async def test_branches(client: AsyncClient) -> None:
    owner = await register(client)
    manager = await add_user(client, owner, Role.Manager)

    created = await client.post(
        "/api/v1/branches",
        json={"name": "Downtown", "address": "12 Main St, Austin, TX"},
        headers=bearer(owner),
    )
    assert created.status_code == 201, created.text
    branch_id = created.json()["id"]

    duplicate = await client.post("/api/v1/branches", json={"name": "downtown"}, headers=bearer(owner))
    assert duplicate.status_code == 409

    # Managers can edit, but not create.
    assert (
        await client.post("/api/v1/branches", json={"name": "Uptown"}, headers=bearer(manager))
    ).status_code == 403
    renamed = await client.patch(
        f"/api/v1/branches/{branch_id}", json={"name": "Downtown Austin"}, headers=bearer(manager)
    )
    assert renamed.json()["name"] == "Downtown Austin"

    branches = (await client.get("/api/v1/branches", headers=bearer(owner))).json()
    assert [b["name"] for b in branches] == ["Main branch", "Downtown Austin"]

    # Two active branches: one can be turned off, but not the last one.
    main_id = branches[0]["id"]
    off = await client.patch(
        f"/api/v1/branches/{branch_id}", json={"is_active": False}, headers=bearer(owner)
    )
    assert off.json()["is_active"] is False
    last = await client.patch(f"/api/v1/branches/{main_id}", json={"is_active": False}, headers=bearer(owner))
    assert last.status_code == 409


async def test_branch_of_another_business_is_not_found(client: AsyncClient) -> None:
    owner = await register(client)
    other = await register(
        client,
        business_name="Corner Shop",
        owner_name="Second Owner",
        username="second",
        email="second@example.com",
        phone="2025550110",
    )
    other_branch = (await client.get("/api/v1/branches", headers=bearer(other))).json()[0]["id"]
    response = await client.patch(
        f"/api/v1/branches/{other_branch}", json={"name": "Mine now"}, headers=bearer(owner)
    )
    assert response.status_code == 404
