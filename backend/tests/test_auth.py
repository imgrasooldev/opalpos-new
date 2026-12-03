from httpx import AsyncClient
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import Branch, User

REGISTER = {
    "business_name": "Test Mart",
    "owner_name": "Owner One",
    "username": "Owner.One",
    "email": "Owner@Example.com",
    "phone": "03001234567",
    "password": "secret-pass-1",
}


async def register(client: AsyncClient, **overrides: str) -> dict[str, str]:
    response = await client.post("/api/v1/auth/register", json={**REGISTER, **overrides})
    assert response.status_code == 201, response.text
    body: dict[str, str] = response.json()
    return body


async def test_register_creates_business_branch_and_owner(client: AsyncClient) -> None:
    tokens = await register(client)

    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "owner@example.com"
    assert me.json()["username"] == "owner.one"
    assert me.json()["role"] == "owner"

    async with SessionLocal() as session:
        branches = (await session.scalars(select(Branch))).all()
        assert [b.name for b in branches] == ["Main branch"]


async def test_register_rejects_duplicate_email(client: AsyncClient) -> None:
    await register(client)
    response = await client.post(
        "/api/v1/auth/register", json={**REGISTER, "username": "other", "phone": "03009999999"}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "account_exists"


async def test_register_rejects_taken_username(client: AsyncClient) -> None:
    await register(client)
    response = await client.post(
        "/api/v1/auth/register",
        json={**REGISTER, "username": "owner.one", "email": "new@example.com", "phone": "03009999999"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "username_taken"


async def test_register_rejects_bad_username(client: AsyncClient) -> None:
    response = await client.post("/api/v1/auth/register", json={**REGISTER, "username": "no spaces!"})
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "username"


async def test_register_needs_email_or_phone(client: AsyncClient) -> None:
    payload = {k: v for k, v in REGISTER.items() if k not in ("email", "phone")}
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_login_with_username_email_or_phone(client: AsyncClient) -> None:
    await register(client)
    for login in ("owner.one", "OWNER.ONE", "owner@example.com", "03001234567"):
        response = await client.post("/api/v1/auth/login", json={"login": login, "password": "secret-pass-1"})
        assert response.status_code == 200, login


async def test_login_with_wrong_password_fails(client: AsyncClient) -> None:
    await register(client)
    response = await client.post(
        "/api/v1/auth/login", json={"login": "owner@example.com", "password": "wrong"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


async def test_old_laravel_bcrypt_password_works_and_is_upgraded(client: AsyncClient) -> None:
    await register(client)
    # bcrypt hash of "secret-pass-1" in Laravel's $2y$ form
    import bcrypt

    laravel_hash = "$2y$" + bcrypt.hashpw(b"secret-pass-1", bcrypt.gensalt(rounds=4)).decode()[4:]
    async with SessionLocal() as session:
        user = await session.scalar(select(User))
        assert user is not None
        user.password_hash = laravel_hash
        await session.commit()

    response = await client.post(
        "/api/v1/auth/login", json={"login": "owner@example.com", "password": "secret-pass-1"}
    )
    assert response.status_code == 200

    async with SessionLocal() as session:
        user = await session.scalar(select(User))
        assert user is not None
        assert user.password_hash.startswith("$argon2")


async def test_refresh_rotates_token(client: AsyncClient) -> None:
    tokens = await register(client)

    first = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert first.status_code == 200
    assert first.json()["refresh_token"] != tokens["refresh_token"]

    reused = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reused.status_code == 401


async def test_logout_revokes_refresh_token(client: AsyncClient) -> None:
    tokens = await register(client)
    response = await client.post("/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 204
    again = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert again.status_code == 401


async def test_me_without_token_is_rejected(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


async def test_health(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.json() == {"status": "ok"}
