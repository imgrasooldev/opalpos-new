import asyncio
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient, Response
from sqlalchemy import select, update

from app.core.database import SessionLocal
from app.models import Branch, RefreshToken, User

REGISTER = {
    "business_name": "Test Mart",
    "owner_name": "Owner One",
    "username": "Owner.One",
    "email": "Owner@Example.com",
    "phone": "2025550123",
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
        "/api/v1/auth/register", json={**REGISTER, "username": "other", "phone": "2025550199"}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "account_exists"


async def test_register_rejects_taken_username(client: AsyncClient) -> None:
    await register(client)
    response = await client.post(
        "/api/v1/auth/register",
        json={**REGISTER, "username": "owner.one", "email": "new@example.com", "phone": "2025550199"},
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
    for login in ("owner.one", "OWNER.ONE", "owner@example.com", "2025550123"):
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


async def refresh(client: AsyncClient, token: str) -> Response:
    return await client.post("/api/v1/auth/refresh", json={"refresh_token": token})


async def open_tokens() -> int:
    async with SessionLocal() as session:
        rows = await session.scalars(select(RefreshToken).where(RefreshToken.revoked_at.is_(None)))
        return len(rows.all())


async def rotated_earlier(seconds: int) -> None:
    async with SessionLocal() as session:
        for row in await session.scalars(select(RefreshToken).where(RefreshToken.revoked_at.is_not(None))):
            assert row.revoked_at is not None
            row.revoked_at -= timedelta(seconds=seconds)
        await session.commit()


async def test_parallel_refreshes_of_one_token_share_the_new_session(client: AsyncClient) -> None:
    """A page sends several requests at once after the access token expired."""
    old = (await register(client))["refresh_token"]

    answers = await asyncio.gather(*(refresh(client, old) for _ in range(6)))

    assert [a.status_code for a in answers] == [200] * 6
    assert len({a.json()["refresh_token"] for a in answers}) == 1
    assert await open_tokens() == 1
    for answer in answers:
        me = await client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {answer.json()['access_token']}"}
        )
        assert me.status_code == 200


async def test_replaced_token_is_refused_after_the_grace_period(client: AsyncClient) -> None:
    old = (await register(client))["refresh_token"]
    new = (await refresh(client, old)).json()["refresh_token"]

    await rotated_earlier(seconds=29)
    assert (await refresh(client, old)).json()["refresh_token"] == new
    await rotated_earlier(seconds=2)
    assert (await refresh(client, old)).status_code == 401
    assert (await refresh(client, new)).status_code == 200


async def test_replaced_token_is_refused_once_the_new_session_ended(client: AsyncClient) -> None:
    """Logged out, or replaced by a PIN switch (the web logs the old session out)."""
    old = (await register(client))["refresh_token"]
    new = (await refresh(client, old)).json()["refresh_token"]

    await client.post("/api/v1/auth/logout", json={"refresh_token": new})

    assert (await refresh(client, old)).status_code == 401
    assert await open_tokens() == 0


async def test_replaced_token_is_refused_after_a_password_reset_or_for_an_inactive_user(
    client: AsyncClient,
) -> None:
    old = (await register(client))["refresh_token"]
    assert (await refresh(client, old)).status_code == 200

    async with SessionLocal() as session:
        user = await session.scalar(select(User))
        assert user is not None
        user.is_active = False
        await session.commit()
    assert (await refresh(client, old)).status_code == 401

    async with SessionLocal() as session:
        user = await session.scalar(select(User))
        assert user is not None
        user.is_active = True
        # What a password reset and every "sign out" do.
        await session.execute(
            update(RefreshToken).where(RefreshToken.revoked_at.is_(None)).values(revoked_at=datetime.now(UTC))
        )
        await session.commit()
    assert (await refresh(client, old)).status_code == 401


async def test_logout_with_a_token_just_replaced_ends_the_new_session(client: AsyncClient) -> None:
    """Log out raced with a refresh: the browser still sent the old token."""
    old = (await register(client))["refresh_token"]
    new = (await refresh(client, old)).json()["refresh_token"]

    assert (await client.post("/api/v1/auth/logout", json={"refresh_token": old})).status_code == 204

    assert (await refresh(client, new)).status_code == 401
    assert await open_tokens() == 0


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
