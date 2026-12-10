import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from tests.test_admin import admin_headers
from tests.test_admin_security import add_admin, auth, login_token
from tests.test_auth import register
from tests.test_invoices import BILLING, paying_shop
from tests.test_support import open_ticket

SEARCH = "/api/v1/admin/search"


async def kinds(client: AsyncClient, headers: dict[str, str], q: str) -> list[tuple[str, str]]:
    response = await client.get(SEARCH, headers=headers, params={"q": q})
    assert response.status_code == 200, response.text
    return [(hit["kind"], hit["title"]) for hit in response.json()["hits"]]


async def test_one_box_finds_shops_people_invoices_and_tickets(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await paying_shop(client, admin)
    invoice = (
        await client.post(
            f"{BILLING}/invoices", headers=admin, json={"business_id": business_id, "amount_cents": 900}
        )
    ).json()
    ticket = await open_ticket(client, owner, subject="Scanner beeps twice")

    assert ("shop", "Test Mart") in await kinds(client, admin, "test mart")
    assert ("person", "Owner One") in await kinds(client, admin, "owner@example")
    assert ("person", "Owner One") in await kinds(client, admin, "(202) 555-0123")  # phone, any format
    assert ("invoice", f"{invoice['number']}: $9.00") in await kinds(client, admin, invoice["number"])
    expected = ("ticket", f"#{ticket['number']} Scanner beeps twice")
    assert expected in await kinds(client, admin, f"#{ticket['number']}")
    assert expected in await kinds(client, admin, "beeps")
    assert await kinds(client, admin, "x") == []  # too short

    # Support admins don't see invoices.
    await add_admin("helper@example.com", "support")
    support = auth(await login_token(client, "helper@example.com", "member-pass-123"))
    assert await kinds(client, support, invoice["number"]) == []
    assert (await client.get(SEARCH, params={"q": "test"})).status_code == 401


async def test_words_in_any_order_store_address_and_best_first(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin = await admin_headers(client)
    await paying_shop(client, admin)  # Test Mart
    for name, user, email, phone in (
        ("Mart of Tests", "a.one", "a@example.com", "2025550111"),
        ("Another Test Mart", "b.one", "b@example.com", "2025550112"),
    ):
        await register(client, business_name=name, username=user, email=email, phone=phone)

    # Words in any order; every word must match.
    assert ("shop", "Test Mart") in await kinds(client, admin, "mart test")
    assert ("shop", "Test Mart") not in await kinds(client, admin, "mart zzz")
    # The exact name comes first, then names that start with the words.
    shops = [title for kind, title in await kinds(client, admin, "test mart") if kind == "shop"]
    assert shops[0] == "Test Mart"
    # People by their shop's name; tickets too.
    assert ("person", "Owner One") in await kinds(client, admin, "owner test mart")
    # "%" and "_" are plain characters, not wildcards.
    assert await kinds(client, admin, "%%") == []
    # A pasted store address finds the shop.
    monkeypatch.setattr(get_settings(), "store_domain", "opalpossystems.com")
    assert ("shop", "Test Mart") in await kinds(client, admin, "https://test-mart.opalpossystems.com/")
