from httpx import AsyncClient

from tests.test_admin import admin_headers
from tests.test_invoices import BILLING, paying_shop


async def bill(client: AsyncClient, admin: dict[str, str], business_id: str) -> dict[str, object]:
    response = await client.post(f"{BILLING}/invoices", headers=admin, json={"business_id": business_id})
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


async def test_half_off_for_two_months_then_full_price(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await paying_shop(client, admin)
    made = await client.post(
        f"{BILLING}/coupons",
        headers=admin,
        json={"code": "welcome50", "percent_off": 50, "duration_months": 2, "max_redemptions": 5},
    )
    assert made.status_code == 201, made.text
    assert made.json()["code"] == "WELCOME50"

    # The owner enters the code on the plan page.
    redeemed = await client.post("/api/v1/subscription/discount", headers=owner, json={"code": "Welcome50"})
    assert redeemed.status_code == 200, redeemed.text
    assert redeemed.json()["summary"] == "50% off for 2 months"
    again = await client.post("/api/v1/subscription/discount", headers=owner, json={"code": "WELCOME50"})
    assert again.status_code == 409

    first = await bill(client, admin, business_id)
    assert (first["amount_cents"], first["discount_cents"], first["discount_code"]) == (
        2950,
        2950,
        "WELCOME50",
    )
    second = await bill(client, admin, business_id)
    assert second["amount_cents"] == 2950
    third = await bill(client, admin, business_id)
    assert (third["amount_cents"], third["discount_cents"]) == (5900, 0)
    mine = (await client.get("/api/v1/subscription/discount", headers=owner)).json()
    assert mine["discount"] is None

    coupons = (await client.get(f"{BILLING}/coupons", headers=admin)).json()
    assert coupons[0]["times_redeemed"] == 1


async def test_one_month_free_and_bad_codes(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await paying_shop(client, admin)
    await client.post(
        f"{BILLING}/coupons",
        headers=admin,
        json={"code": "FREEMONTH", "percent_off": 100, "duration_months": 1},
    )
    both = await client.post(
        f"{BILLING}/coupons", headers=admin, json={"code": "BAD", "percent_off": 10, "amount_off_cents": 100}
    )
    assert both.status_code == 422
    assert (
        await client.post("/api/v1/subscription/discount", headers=owner, json={"code": "NOPE1"})
    ).status_code == 422

    applied = await client.post(
        f"{BILLING}/shops/{business_id}/discount", headers=admin, json={"code": "freemonth"}
    )
    assert applied.status_code == 200, applied.text
    free = await bill(client, admin, business_id)
    assert (free["amount_cents"], free["status"]) == (0, "paid")


async def test_credit_pays_the_next_invoice_and_refunds(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await paying_shop(client, admin)
    added = await client.post(
        f"{BILLING}/shops/{business_id}/credit",
        headers=admin,
        json={"amount_cents": 7000, "reason": "Goodwill"},
    )
    assert added.json()["credit_cents"] == 7000

    paid = await bill(client, admin, business_id)
    assert (paid["paid_cents"], paid["status"]) == (5900, "paid")
    partly = await bill(client, admin, business_id)
    assert (partly["paid_cents"], partly["status"]) == (1100, "open")
    extras = (await client.get(f"{BILLING}/shops/{business_id}/extras", headers=admin)).json()
    assert extras["credit_cents"] == 0

    # A card payment for the rest, then a partial refund to credit and one to the card.
    payment = (
        await client.post(
            f"{BILLING}/payments",
            headers=admin,
            json={
                "business_id": business_id,
                "invoice_id": partly["id"],
                "amount_cents": 4800,
                "method": "card",
            },
        )
    ).json()
    url = f"{BILLING}/payments/{payment['id']}/refunds"
    assert (
        await client.post(
            url, headers=admin, json={"amount_cents": 1000, "reason": "Overcharge", "to_credit": True}
        )
    ).status_code == 201
    assert (
        await client.post(url, headers=admin, json={"amount_cents": 500, "reason": "Card refund"})
    ).status_code == 201
    too_much = await client.post(url, headers=admin, json={"amount_cents": 4000, "reason": "Again"})
    assert too_much.status_code == 422
    assert len((await client.get(url, headers=admin)).json()) == 2
    shop_view = (await client.get("/api/v1/subscription/discount", headers=owner)).json()
    assert shop_view["credit_cents"] == 1000
    # A payment with refunds can't be removed.
    assert (await client.delete(f"{BILLING}/payments/{payment['id']}", headers=admin)).status_code == 409
    manual_credit = await client.post(
        f"{BILLING}/payments",
        headers=admin,
        json={"business_id": business_id, "amount_cents": 100, "method": "credit"},
    )
    assert manual_credit.status_code == 422
