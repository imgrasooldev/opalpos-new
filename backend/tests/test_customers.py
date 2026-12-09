"""Customers: directory, groups, consent, import / export and the public sign-up form."""

from datetime import date
from typing import Any

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_auth import register
from tests.test_business import add_user, bearer

API = "/api/v1"


async def _post(
    client: AsyncClient, who: dict[str, str], path: str, body: dict[str, Any], code: int = 201
) -> Any:
    response = await client.post(f"{API}/{path}", json=body, headers=bearer(who))
    assert response.status_code == code, response.text
    return response.json()


async def test_customers(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    vip = await _post(client, owner, "customer-groups", {"name": "VIP"})
    await _post(client, owner, "customer-groups", {"name": "vip"}, 409)
    wholesale = await _post(client, owner, "price-lists", {"name": "Wholesale"})

    # Quick add at checkout: only a phone number. US numbers are kept as 10 digits.
    quick = await _post(client, owner, "customers", {"phone": "+1 (212) 555-0123", "source": "checkout"})
    assert (
        quick["phone"] == "2125550123" and quick["name"] == "(212) 555-0123" and quick["source"] == "checkout"
    )
    await _post(client, owner, "customers", {}, 422)
    await _post(client, owner, "customers", {"first_name": "X", "phone": "555-0123"}, 422)
    await _post(client, owner, "customers", {"first_name": "X", "phone": "212.555.0123"}, 409)
    # SMS consent needs a phone number.
    await _post(client, owner, "customers", {"first_name": "X", "sms_marketing": True}, 422)

    ana = await _post(
        client,
        owner,
        "customers",
        {
            "first_name": "Ana",
            "last_name": "Lopez",
            "phone": "(512) 555-0188",
            "email": "Ana@Example.com",
            "birthday": "1995-04-25",
            "state": "tx",
            "postal_code": "78701",
            "price_list_id": wholesale["id"],
            "group_ids": [vip["id"]],
            "sms_marketing": True,
            "id_checked": True,
            "source": "id_scan",
        },
    )
    assert ana["email"] == "ana@example.com" and ana["state"] == "TX" and ana["age"] >= 30
    assert ana["group_ids"] == [vip["id"]] and ana["marketing_updated_at"] and ana["id_checked_at"]
    await _post(client, owner, "customers", {"first_name": "Copy", "email": "ANA@example.com"}, 409)

    # Search by any part of the phone, name or email.
    async def find(**params: Any) -> list[str]:
        page = (await client.get(f"{API}/customers", params=params, headers=h)).json()
        return [row["name"] for row in page["items"]]

    assert await find(search="555-0188") == ["Ana Lopez"]
    assert await find(search="0123") == ["(212) 555-0123"]
    assert await find(search="ana lop") == ["Ana Lopez"]
    assert await find(group_id=vip["id"]) == ["Ana Lopez"]
    assert await find(marketing="sms") == ["Ana Lopez"]
    assert await find(birthday_month=4) == ["Ana Lopez"]
    assert len(await find()) == 2

    # Edit: turning SMS off records when.
    body = {k: v for k, v in ana.items() if k in {"first_name", "last_name", "phone", "email", "birthday"}}
    edited = await client.put(f"{API}/customers/{ana['id']}", json=body | {"note": "Likes mango"}, headers=h)
    assert edited.status_code == 200, edited.text
    out = edited.json()
    assert out["sms_marketing"] is False and out["group_ids"] == [] and out["note"] == "Likes mango"
    assert out["marketing_updated_at"] >= ana["marketing_updated_at"]

    # Bulk: add both to VIP, then delete the quick one.
    bulk = await _post(
        client,
        owner,
        "customers/bulk",
        {"action": "add_group", "ids": [ana["id"], quick["id"]], "group_id": vip["id"]},
        200,
    )
    assert bulk["changed"] == 2
    groups = (await client.get(f"{API}/customer-groups", headers=h)).json()
    assert groups[0]["members"] == 2
    assert (await _post(client, owner, "customers/bulk", {"action": "delete", "ids": [quick["id"]]}, 200))[
        "changed"
    ] == 1
    # Deleting a group keeps its customers.
    assert (await client.delete(f"{API}/customer-groups/{vip['id']}", headers=h)).status_code == 204
    assert (await client.get(f"{API}/customers/{ana['id']}", headers=h)).json()["group_ids"] == []


async def test_permissions_and_isolation(client: AsyncClient) -> None:
    owner = await register(client)
    cashier = await add_user(client, owner, Role.Cashier)
    ana = await _post(client, cashier, "customers", {"first_name": "Ana", "phone": "5125550188"})
    # Cashiers can add and look up customers, but not change, delete or export them.
    assert (await client.get(f"{API}/customers", params={"search": "0188"}, headers=bearer(cashier))).json()[
        "total"
    ] == 1
    body = {"first_name": "Changed"}
    assert (
        await client.put(f"{API}/customers/{ana['id']}", json=body, headers=bearer(cashier))
    ).status_code == 403
    assert (await client.delete(f"{API}/customers/{ana['id']}", headers=bearer(cashier))).status_code == 403
    assert (await client.get(f"{API}/customers/export", headers=bearer(cashier))).status_code == 403

    other = await register(
        client,
        business_name="Other Shop",
        username="other.owner",
        email="other@example.com",
        phone="2025550199",
    )
    assert (await client.get(f"{API}/customers/{ana['id']}", headers=bearer(other))).status_code == 404
    assert (await client.get(f"{API}/customers", headers=bearer(other))).json()["total"] == 0
    # The same phone can be a customer of another shop.
    await _post(client, other, "customers", {"first_name": "Ana", "phone": "5125550188"})


async def test_import_export(client: AsyncClient) -> None:
    owner = await register(client)
    h = bearer(owner)
    await _post(client, owner, "customers", {"first_name": "Ana", "phone": "5125550188"})
    text = (
        "First Name,Last Name,Phone Number,Email Address,Birthday,Groups,Email Subscription,SMS Subscription\n"
        "Ana,Lopez,512-555-0188,ana@example.com,04/25/1995,VIP; Vape club,yes,\n"
        "Ben,Ray,(737) 555-0101,,1990-01-02,VIP,,yes\n"
        "Bad,Phone,12345,,,,,\n"
        ",,,,,,,\n"
        "Cy,,,cy@example.com,13/45/1990,,,\n"
    )
    result = (await client.post(f"{API}/customers/import", json={"csv": text}, headers=h)).json()
    assert (result["created"], result["updated"], result["skipped"]) == (1, 1, 2), result
    assert result["errors"][0].startswith("Row 4: phone") and result["errors"][1].startswith(
        "Row 6: Birthday"
    )

    page = (await client.get(f"{API}/customers", headers=h)).json()
    rows = {r["name"]: r for r in page["items"]}
    assert rows["Ana Lopez"]["email"] == "ana@example.com" and rows["Ana Lopez"]["groups"] == [
        "Vape club",
        "VIP",
    ]
    assert rows["Ana Lopez"]["email_marketing"] and rows["Ben Ray"]["sms_marketing"]

    export = await client.get(f"{API}/customers/export", headers=h)
    lines = export.text.lstrip("﻿").splitlines()
    assert lines[0].startswith("First Name,Last Name,Phone Number") and len(lines) == 3
    # Exported file imports again without changes or new customers.
    again = (await client.post(f"{API}/customers/import", json={"csv": export.text}, headers=h)).json()
    assert (again["created"], again["updated"], again["skipped"]) == (0, 2, 0)


async def test_signup_form(client: AsyncClient) -> None:
    owner = await register(client, business_name="Cloud Nine Smoke Shop")
    h = bearer(owner)
    slug = (await client.get(f"{API}/business", headers=h)).json()["slug"]
    adult = date(date.today().year - 30, 1, 15).isoformat()
    teen = date(date.today().year - 19, 1, 15).isoformat()

    info = (await client.get(f"{API}/stores/{slug}/join")).json()
    assert info == {"name": "Cloud Nine Smoke Shop", "enabled": False}
    form = {"first_name": "Dee", "phone": "7375550142", "birthday": adult, "sms_marketing": True}
    assert (await client.post(f"{API}/stores/{slug}/join", json=form)).status_code == 404

    assert (await client.put(f"{API}/customers/signup-form", json={"enabled": True}, headers=h)).json()[
        "enabled"
    ]
    assert (await client.post(f"{API}/stores/{slug}/join", json=form)).status_code == 204
    # Under 21: refused. Bots (hidden field filled) are quietly ignored.
    under = await client.post(
        f"{API}/stores/{slug}/join", json=form | {"birthday": teen, "phone": "7375550143"}
    )
    assert under.status_code == 422 and under.json()["error"]["code"] == "under_21"
    bot = await client.post(f"{API}/stores/{slug}/join", json=form | {"phone": "7375550144", "website": "x"})
    assert bot.status_code == 204
    # Joining again doesn't change the name or tell anyone the number was already there.
    again = await client.post(f"{API}/stores/{slug}/join", json=form | {"first_name": "Someone else"})
    assert again.status_code == 204

    page = (await client.get(f"{API}/customers", headers=h)).json()
    assert [(r["name"], r["source"], r["sms_marketing"]) for r in page["items"]] == [("Dee", "signup", True)]
    assert (await client.get(f"{API}/stores/no-such-shop/join")).status_code == 404

    qr = await client.get(f"{API}/customers/qr", params={"url": f"https://x.test/join/{slug}"}, headers=h)
    assert qr.status_code == 200 and qr.headers["content-type"].startswith("image/svg")
    assert 'xmlns="http://www.w3.org/2000/svg"' in qr.text
