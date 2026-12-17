from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_auth import register
from tests.test_business import add_user, bearer

API = "/api/v1"


async def _search(client: AsyncClient, who: dict[str, str], q: str) -> list[dict[str, str]]:
    response = await client.get(f"{API}/search", params={"q": q}, headers=bearer(who))
    assert response.status_code == 200, response.text
    hits: list[dict[str, str]] = response.json()["hits"]
    return hits


async def test_shop_search(client: AsyncClient) -> None:
    owner = await register(client)
    item = await client.post(
        f"{API}/products",
        json={
            "name": "Mango Ice Vape",
            "variants": [{"price": "19.99", "sku": "MNG-5", "barcode": "0123456789"}],
        },
        headers=bearer(owner),
    )
    assert item.status_code == 201, item.text
    await client.post(
        f"{API}/products", json={"name": "Glass Pipe", "variants": [{"price": "9"}]}, headers=bearer(owner)
    )
    customer = await client.post(
        f"{API}/customers",
        json={"first_name": "Maria", "last_name": "Lopez", "phone": "(212) 555-0199"},
        headers=bearer(owner),
    )
    assert customer.status_code == 201, customer.text

    # Words in any order; SKU, barcode and phone digits; one letter is too short.
    hits = await _search(client, owner, "ice mango")
    assert [(h["kind"], h["title"]) for h in hits] == [("item", "Mango Ice Vape")]
    assert hits[0]["link"] == f"/items/{item.json()['id']}"
    assert [h["title"] for h in await _search(client, owner, "mng-5")] == ["Mango Ice Vape"]
    assert [h["title"] for h in await _search(client, owner, "0123456789")] == ["Mango Ice Vape"]
    phone = await _search(client, owner, "5550199")
    assert [(h["kind"], h["title"]) for h in phone] == [("customer", "Maria Lopez")]
    assert await _search(client, owner, "m") == []
    people = await _search(client, owner, "owner")
    assert [h["kind"] for h in people] == ["person"]

    # A cashier sees no staff; another shop sees nothing of this one.
    cashier = await add_user(client, owner, Role.Cashier)
    assert all(h["kind"] != "person" for h in await _search(client, cashier, "owner"))
    other = await register(
        client, username="other.owner", email="other@example.com", phone="2025550188", business_name="Other"
    )
    assert await _search(client, other, "mango") == []
