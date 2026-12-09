"""Shop settings: business profile, locations, taxes, receipts, numbering, payments, age check, notifications."""

from decimal import Decimal

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_auth import register
from tests.test_business import add_user, bearer

PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="


async def test_business_profile(client: AsyncClient) -> None:
    owner = await register(client)
    saved = await client.patch(
        "/api/v1/business",
        json={
            "legal_name": "Cloud Nine Vapes LLC",
            "tax_id": "123456789",
            "website": "cloudnine.com",
            "address_line1": "1200 Congress Ave",
            "city": "Austin",
            "state": "tx",
            "postal_code": "78701",
            "logo": PNG,
            "date_format": "YYYY-MM-DD",
            "time_format": "24h",
            "fiscal_year_start": 7,
            "week_start": "monday",
        },
        headers=bearer(owner),
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["tax_id"] == "12-3456789"
    assert body["website"] == "https://cloudnine.com"
    assert body["state"] == "TX" and body["country"] == "US"
    assert body["logo"] == PNG and body["fiscal_year_start"] == 7

    # Clearing an optional field; required ones ignore null.
    cleared = await client.patch(
        "/api/v1/business", json={"legal_name": "", "date_format": None}, headers=bearer(owner)
    )
    assert cleared.json()["legal_name"] is None
    assert cleared.json()["date_format"] == "YYYY-MM-DD"

    for bad in (
        {"state": "ZZ"},
        {"postal_code": "1234"},
        {"tax_id": "12-34"},
        {"logo": "data:image/gif;base64,AAAA"},
        {"date_format": "DD.MM.YY"},
    ):
        response = await client.patch("/api/v1/business", json=bad, headers=bearer(owner))
        assert response.status_code == 422, bad


async def test_location_address_and_hours(client: AsyncClient) -> None:
    owner = await register(client)
    week = [{"day": d, "open": "10:00", "close": "22:00", "closed": d == 0} for d in range(7)]
    created = await client.post(
        "/api/v1/branches",
        json={
            "name": "Downtown",
            "address": "500 Main St",
            "city": "Dallas",
            "state": "TX",
            "postal_code": "75201",
            "phone": "2145550100",
            "hours": week,
        },
        headers=bearer(owner),
    )
    assert created.status_code == 201, created.text
    branch = created.json()
    assert branch["city"] == "Dallas" and branch["hours"][0]["closed"] is True

    missing_day = await client.patch(
        f"/api/v1/branches/{branch['id']}", json={"hours": week[:6]}, headers=bearer(owner)
    )
    assert missing_day.status_code == 422
    backwards = [dict(h, open="22:00", close="10:00") for h in week]
    assert (
        await client.patch(
            f"/api/v1/branches/{branch['id']}", json={"hours": backwards}, headers=bearer(owner)
        )
    ).status_code == 422


async def test_settings_defaults_and_sections(client: AsyncClient) -> None:
    owner = await register(client)
    defaults = (await client.get("/api/v1/settings", headers=bearer(owner))).json()
    assert defaults["age_check"]["minimum_age"] == 21
    assert defaults["numbering"]["sale"]["prefix"] == "S-"
    assert [m["key"] for m in defaults["payments"]["methods"] if m["enabled"]] == ["cash", "card"]
    assert defaults["notifications"]["daily_summary"]["enabled"] is False

    receipt = dict(defaults["receipt"], footer="See you soon!", return_policy="Returns within 14 days.")
    saved = await client.put("/api/v1/settings/receipt", json=receipt, headers=bearer(owner))
    assert saved.status_code == 200, saved.text
    assert saved.json()["receipt"]["footer"] == "See you soon!"

    payments = defaults["payments"]
    payments["methods"].append({"key": "custom_zelle", "name": "Zelle", "enabled": True})
    payments["quick_cash"] = [20, 5, 5, 100]
    payments["cash_rounding"] = "nickel"
    payments["tips"] = {"enabled": True, "percents": [20, 15], "allow_custom": False}
    saved = await client.put("/api/v1/settings/payments", json=payments, headers=bearer(owner))
    assert saved.status_code == 200, saved.text
    assert saved.json()["payments"]["quick_cash"] == [5, 20, 100]
    assert saved.json()["payments"]["tips"]["percents"] == [15, 20]

    notifications = defaults["notifications"]
    notifications["daily_summary"] = {"enabled": True, "recipients": ["boss@example.com"]}
    saved = await client.put("/api/v1/settings/notifications", json=notifications, headers=bearer(owner))
    assert saved.status_code == 200, saved.text

    numbering = defaults["numbering"]
    numbering["sale"] = {"prefix": "CN-", "include_year": True, "digits": 6, "next_number": 1001}
    saved = await client.put("/api/v1/settings/numbering", json=numbering, headers=bearer(owner))
    assert saved.json()["numbering"]["sale"]["next_number"] == 1001

    age = dict(defaults["age_check"], when="every_sale")
    assert (
        await client.put("/api/v1/settings/age_check", json=age, headers=bearer(owner))
    ).status_code == 200

    # What is wrong comes back as a short message.
    for section, body in (
        ("payments", dict(payments, methods=[m for m in payments["methods"] if m["key"] != "cash"])),
        ("payments", dict(payments, methods=[dict(m, enabled=False) for m in payments["methods"]])),
        ("age_check", dict(age, minimum_age=16)),
        ("notifications", dict(notifications, low_stock={"enabled": True, "recipients": []})),
        (
            "numbering",
            dict(numbering, sale={"prefix": "s 1", "include_year": False, "digits": 5, "next_number": 1}),
        ),
        ("receipt", dict(receipt, surprise=True)),
    ):
        response = await client.put(f"/api/v1/settings/{section}", json=body, headers=bearer(owner))
        assert response.status_code == 422, (section, response.text)
    assert (await client.put("/api/v1/settings/nope", json={}, headers=bearer(owner))).status_code == 422

    # A cashier reads what the till needs, but not the alert emails, and can't save.
    cashier = await add_user(client, owner, Role.Cashier)
    seen = (await client.get("/api/v1/settings", headers=bearer(cashier))).json()
    assert seen["receipt"]["footer"] == "See you soon!" and seen["notifications"] is None
    assert (
        await client.put("/api/v1/settings/receipt", json=receipt, headers=bearer(cashier))
    ).status_code == 403


async def test_taxes(client: AsyncClient) -> None:
    owner = await register(client)
    other = await register(
        client,
        business_name="Corner Shop",
        owner_name="Second Owner",
        username="second",
        email="second@example.com",
        phone="2025550110",
    )
    main = (await client.get("/api/v1/branches", headers=bearer(owner))).json()[0]

    state = await client.post(
        "/api/v1/taxes", json={"name": "Texas sales tax", "rate": "6.25"}, headers=bearer(owner)
    )
    assert state.status_code == 201, state.text
    assert state.json()["all_locations"] is True and state.json()["branch_ids"] == []
    excise = await client.post(
        "/api/v1/taxes",
        json={
            "name": "E-liquid excise",
            "kind": "excise",
            "rate_type": "per_ml",
            "rate": "0.05",
            "all_locations": False,
            "branch_ids": [main["id"]],
        },
        headers=bearer(owner),
    )
    assert excise.status_code == 201, excise.text
    assert excise.json()["branch_ids"] == [main["id"]]

    for bad in (
        {"name": "Texas sales tax", "rate": "1"},  # name taken
        {"name": "Odd", "rate": "1", "rate_type": "per_unit"},  # sales tax must be a percent
        {"name": "Huge", "rate": "150"},
        {"name": "Nowhere", "rate": "1", "all_locations": False},
    ):
        response = await client.post("/api/v1/taxes", json=bad, headers=bearer(owner))
        assert response.status_code in (409, 422), bad

    updated = await client.patch(
        f"/api/v1/taxes/{state.json()['id']}",
        json={"name": "Texas sales tax", "rate": "8.25", "is_active": False},
        headers=bearer(owner),
    )
    assert Decimal(updated.json()["rate"]) == Decimal("8.25") and updated.json()["is_active"] is False
    rows = (await client.get("/api/v1/taxes", headers=bearer(owner))).json()
    assert [r["name"] for r in rows] == ["E-liquid excise", "Texas sales tax"]

    # Another shop can't see, use or change them.
    assert (await client.get("/api/v1/taxes", headers=bearer(other))).json() == []
    foreign = await client.post(
        "/api/v1/taxes",
        json={"name": "Mine", "rate": "1", "all_locations": False, "branch_ids": [main["id"]]},
        headers=bearer(other),
    )
    assert foreign.status_code == 404
    assert (
        await client.delete(f"/api/v1/taxes/{excise.json()['id']}", headers=bearer(other))
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/taxes/{excise.json()['id']}", headers=bearer(owner))
    ).status_code == 204
