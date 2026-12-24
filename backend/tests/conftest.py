"""Tests run against DATABASE_URL. Locally that defaults to a SQLite file; CI uses PostgreSQL 17."""

import json
import os
from collections.abc import AsyncIterator
from typing import Any

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("NEW_SHOPS_NEED_APPROVAL", "false")  # test_approval.py turns it on
os.environ.setdefault("JWT_SECRET", "test-secret-that-is-at-least-32-characters-long")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test.sqlite3")

import pytest
from httpx import ASGITransport, AsyncClient, Request, Response
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher
from sqlalchemy import event, text

from app.core import security
from app.core.database import engine
from app.main import app
from app.models import Base

# Speed only, tests check behaviour not hash strength: argon2 at its lightest (~1 ms instead of ~200 ms).
security.password_hash = PasswordHash(
    (Argon2Hasher(time_cost=1, memory_cost=1024, parallelism=1), BcryptHasher(rounds=4))
)

IS_SQLITE = engine.dialect.name == "sqlite"

if IS_SQLITE:
    # The test file can be lost on a crash; skip waiting for the disk on every write.
    @event.listens_for(engine.sync_engine, "connect")
    def _fast_sqlite(connection, _record):  # type: ignore[no-untyped-def]
        cursor = connection.cursor()
        cursor.execute("PRAGMA synchronous=OFF")
        cursor.execute("PRAGMA journal_mode=MEMORY")
        cursor.close()


_schema_ready = False


@pytest.fixture(autouse=True)
async def clean_database() -> AsyncIterator[None]:
    """Tables are made once per run; before each test every row is removed (much faster than re-creating)."""
    global _schema_ready
    async with engine.begin() as connection:
        if not _schema_ready:
            await connection.run_sync(Base.metadata.drop_all)
            await connection.run_sync(Base.metadata.create_all)
            _schema_ready = True
        elif IS_SQLITE:
            for table in reversed(Base.metadata.sorted_tables):
                await connection.execute(table.delete())
        else:
            names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
            await connection.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    yield


class OpalClient(AsyncClient):
    """response.json() is the data itself, as the web app reads it (web/src/lib/backend.ts).
    test_responses.py checks the shape around it with a plain client."""

    async def send(self, request: Request, **options: Any) -> Response:
        response = await super().send(request, **options)
        if response.headers.get("content-type") == "application/json" and response.content:
            body = response.json()
            if isinstance(body, dict) and body.get("success") is True and "data" in body:
                data = {"items": body["data"], **body["meta"]} if "meta" in body else body["data"]
                response._content = json.dumps(data).encode()
        return response


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with OpalClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        yield http


@pytest.fixture(scope="session", autouse=True)
async def dispose_engine() -> AsyncIterator[None]:
    yield
    await engine.dispose()
