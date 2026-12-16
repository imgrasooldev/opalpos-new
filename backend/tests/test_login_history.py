from httpx import AsyncClient

from app.modules.auth.logins import device_of
from tests.test_admin import admin_headers
from tests.test_plans import shop

CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0 Safari/537.36"
)
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"
)


def test_device_names() -> None:
    assert device_of(CHROME) == "Chrome on Windows"
    assert device_of(IPHONE) == "Safari on iPhone"
    assert device_of(None) == "Unknown device"


async def test_good_and_bad_logins_are_in_the_shop_history(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    _, business_id = await shop(client)
    url = "/api/v1/auth/login"
    bad = await client.post(
        url, json={"login": "owner.one", "password": "wrong-pass-1"}, headers={"User-Agent": IPHONE}
    )
    assert bad.status_code == 401
    good = await client.post(
        url, json={"login": "owner.one", "password": "secret-pass-1"}, headers={"User-Agent": CHROME}
    )
    assert good.status_code == 200
    await client.post(url, json={"login": "nobody.here", "password": "x-pass-123"})

    page = (await client.get(f"/api/v1/admin/businesses/{business_id}/logins", headers=admin)).json()
    assert page["total"] == 2  # the unknown name belongs to no shop
    newest, older = page["items"]
    assert (newest["success"], newest["device"], newest["user_name"]) == (
        True,
        "Chrome on Windows",
        "Owner One",
    )
    assert (older["success"], older["reason_text"], older["device"]) == (
        False,
        "Wrong login or password",
        "Safari on iPhone",
    )
    assert page["failed_24h"] == 1
    failed = (
        await client.get(f"/api/v1/admin/businesses/{business_id}/logins?result=failed", headers=admin)
    ).json()
    assert failed["total"] == 1
