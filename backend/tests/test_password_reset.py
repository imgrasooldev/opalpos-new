"""Forgot / reset password with an emailed 6-digit code."""

import re

import pytest
from httpx import AsyncClient

from app.core import mailer
from tests.test_auth import REGISTER, register

FORGOT = "/api/v1/auth/password/forgot"
RESET = "/api/v1/auth/password/reset"


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    sent: list[dict[str, str]] = []

    def fake_send(to: str, subject: str, body: str) -> None:
        if "code" in subject.lower():  # only reset codes (not the welcome email at sign-up)
            sent.append({"to": to, "subject": subject, "body": body})

    monkeypatch.setattr(mailer, "_send", fake_send)
    return sent


def code_in(email: dict[str, str]) -> str:
    match = re.search(r"\b(\d{6})\b", email["body"])
    assert match
    return match.group(1)


async def test_reset_with_emailed_code(client: AsyncClient, outbox: list[dict[str, str]]) -> None:
    tokens = await register(client)

    answer = await client.post(FORGOT, json={"login": "owner.one"})
    assert answer.status_code == 200
    assert outbox[0]["to"] == "owner@example.com"
    code = code_in(outbox[0])

    reset = await client.post(RESET, json={"login": "owner.one", "code": code, "password": "brand-new-pass"})
    assert reset.status_code == 204, reset.text

    login = await client.post("/api/v1/auth/login", json={"login": "owner.one", "password": "brand-new-pass"})
    assert login.status_code == 200
    old = await client.post(
        "/api/v1/auth/login", json={"login": "owner.one", "password": REGISTER["password"]}
    )
    assert old.status_code == 401
    # Every old session is signed out.
    refresh = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh.status_code == 401
    # A code works once.
    again = await client.post(RESET, json={"login": "owner.one", "code": code, "password": "another-pass-1"})
    assert again.status_code == 400


async def test_unknown_account_gets_same_answer(client: AsyncClient, outbox: list[dict[str, str]]) -> None:
    await register(client)
    known = await client.post(FORGOT, json={"login": "owner.one"})
    unknown = await client.post(FORGOT, json={"login": "nobody.here"})
    assert known.json() == unknown.json()
    assert len(outbox) == 1


async def test_wrong_code_is_limited(client: AsyncClient, outbox: list[dict[str, str]]) -> None:
    await register(client)
    await client.post(FORGOT, json={"login": "owner@example.com"})
    code = code_in(outbox[0])
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        response = await client.post(
            RESET, json={"login": "owner.one", "code": wrong, "password": "brand-new-pass"}
        )
        assert response.status_code == 400
    # After 5 wrong tries even the right code stops working.
    right = await client.post(RESET, json={"login": "owner.one", "code": code, "password": "brand-new-pass"})
    assert right.status_code == 429
    assert right.json()["error"]["code"] == "locked"


async def test_new_code_replaces_old_one(client: AsyncClient, outbox: list[dict[str, str]]) -> None:
    await register(client)
    await client.post(FORGOT, json={"login": "owner.one"})
    await client.post(FORGOT, json={"login": "owner.one"})
    first, second = code_in(outbox[0]), code_in(outbox[1])
    if first != second:
        old = await client.post(
            RESET, json={"login": "owner.one", "code": first, "password": "brand-new-pass"}
        )
        assert old.status_code == 400
    new = await client.post(RESET, json={"login": "owner.one", "code": second, "password": "brand-new-pass"})
    assert new.status_code == 204
