"""Emails to shop owners: welcome at sign-up, invite link for shops an admin adds, paused / back on."""

import re

import pytest
from httpx import AsyncClient

from app.core import mailer
from app.core.config import get_settings
from tests.test_admin import admin_headers
from tests.test_auth import register

ADD = "/api/v1/admin/businesses"


@pytest.fixture
def mails(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    sent: list[dict[str, str]] = []
    monkeypatch.setattr(
        mailer, "_send", lambda to, subject, body: sent.append({"to": to, "subject": subject, "body": body})
    )
    monkeypatch.setattr(get_settings(), "store_domain", "opalpossystems.com")
    monkeypatch.setattr(get_settings(), "app_domain", "app.opalpossystems.com")
    return sent


def to(mails: list[dict[str, str]], address: str) -> list[dict[str, str]]:
    return [m for m in mails if m["to"] == address]


def new_shop(**extra: str) -> dict[str, str]:
    return {
        "business_name": "Puff Palace",
        "owner_name": "Dana Cruz",
        "username": "puff.palace",
        "email": "dana@example.com",
        "slug": "puffpalace",
        **extra,
    }


async def test_sign_up_sends_a_welcome_with_username_and_links(
    client: AsyncClient, mails: list[dict[str, str]]
) -> None:
    await register(client)
    [welcome] = to(mails, "owner@example.com")
    assert welcome["subject"].startswith("Welcome to OpalPOS")
    assert "Username: owner.one" in welcome["body"]
    assert "https://" in welcome["body"] and ".opalpossystems.com" in welcome["body"]  # the store address
    assert "Forgot your password? Reset it" in welcome["body"]
    assert "- Free trial ends:" in welcome["body"]
    assert "password" not in welcome["body"].lower().split("username")[1].split("\n")[0]  # never the password


async def test_admin_added_shop_gets_a_set_password_link(
    client: AsyncClient, mails: list[dict[str, str]]
) -> None:
    admin = await admin_headers(client)
    no_email = {k: v for k, v in new_shop().items() if k != "email"}
    neither = await client.post(ADD, json=no_email, headers=admin)
    assert neither.status_code == 422
    assert neither.json()["error"]["code"] == "email_or_password"

    created = await client.post(ADD, json=new_shop(), headers=admin)
    assert created.status_code == 201, created.text
    [invite] = to(mails, "dana@example.com")
    assert invite["subject"].startswith("Set up your OpalPOS account")
    assert "https://puffpalace.opalpossystems.com" in invite["body"]
    assert "Username: puff.palace" in invite["body"]
    match = re.search(r"https://app\.opalpossystems\.com/set-password\?token=(\S+)", invite["body"])
    assert match
    token = match.group(1)

    ok = await client.post("/api/v1/auth/password/set", json={"token": token, "password": "dana-own-pass"})
    assert ok.status_code == 204, ok.text
    login = await client.post(
        "/api/v1/auth/login", json={"login": "puff.palace", "password": "dana-own-pass"}
    )
    assert login.status_code == 200
    again = await client.post("/api/v1/auth/password/set", json={"token": token, "password": "other-pass-99"})
    assert again.status_code == 400  # the link works once


async def test_admin_added_shop_with_a_first_password_gets_a_welcome(
    client: AsyncClient, mails: list[dict[str, str]]
) -> None:
    admin = await admin_headers(client)
    created = await client.post(ADD, json=new_shop(password="first-pass-123"), headers=admin)
    assert created.status_code == 201
    [welcome] = to(mails, "dana@example.com")
    assert welcome["subject"].startswith("Welcome to OpalPOS")
    assert "first-pass-123" not in welcome["body"]


async def test_owner_hears_when_the_shop_is_paused_and_back_on(
    client: AsyncClient, mails: list[dict[str, str]]
) -> None:
    admin = await admin_headers(client)
    business_id = (await client.post(ADD, json=new_shop(password="first-pass-123"), headers=admin)).json()[
        "id"
    ]
    mails.clear()
    await client.patch(f"{ADD}/{business_id}", json={"is_active": False}, headers=admin)
    await client.patch(f"{ADD}/{business_id}", json={"name": "Puff Palace 2"}, headers=admin)  # no email
    await client.patch(f"{ADD}/{business_id}", json={"is_active": True}, headers=admin)
    subjects = [m["subject"] for m in to(mails, "dana@example.com")]
    assert subjects == [
        "Your OpalPOS shop Puff Palace is paused",
        "Your OpalPOS shop Puff Palace 2 is active again",
    ]


async def test_reset_email_has_a_button_that_fills_in_the_code(
    client: AsyncClient, mails: list[dict[str, str]]
) -> None:
    await register(client)
    mails.clear()
    await client.post("/api/v1/auth/password/forgot", json={"login": "owner.one"})
    [email] = mails
    code = re.search(r"code: ([0-9]{6})", email["subject"])
    assert code
    assert (
        f"https://app.opalpossystems.com/reset-password?login=owner.one&code={code.group(1)}" in email["body"]
    )
