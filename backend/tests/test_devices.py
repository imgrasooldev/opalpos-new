"""Admin → Registers: every shop's registers, online, browser and app version."""

from httpx import AsyncClient

from app.modules.auth.models import Role
from tests.test_admin import admin_headers
from tests.test_auth import register
from tests.test_business import add_user, bearer

API = "/api/v1"
CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


async def test_all_registers_in_one_place(client: AsyncClient) -> None:
    owner = await register(client)
    main = (await client.get(f"{API}/branches", headers=bearer(owner))).json()[0]
    front = (
        await client.post(
            f"{API}/registers", headers=bearer(owner), json={"name": "Front", "branch_id": main["id"]}
        )
    ).json()
    await client.post(
        f"{API}/registers", headers=bearer(owner), json={"name": "Back", "branch_id": main["id"]}
    )
    cashier = await add_user(client, owner, Role.Cashier)
    paired = (
        await client.post(
            f"{API}/registers/pair",
            headers=bearer(cashier),
            json={"code": front["pair_code"], "device_name": "Counter PC"},
        )
    ).json()
    here = await client.get(
        f"{API}/register",
        headers=bearer(cashier)
        | {"X-Register-Token": paired["device_token"], "X-App-Version": "abc1234", "User-Agent": CHROME},
    )
    assert here.status_code == 200

    admin = await admin_headers(client)
    page = (await client.get(f"{API}/admin/devices", headers=admin, params={"current": "def5678"})).json()
    assert page["total"] == 2 and page["counts"]["online"] == 1 and page["counts"]["unpaired"] == 1
    row = next(d for d in page["items"] if d["name"] == "Front")
    assert row["online"] and row["browser"] == "Chrome on Windows" and row["app_version"] == "abc1234"
    assert row["outdated"] and row["device_name"] == "Counter PC" and row["shop"]
    assert page["versions"] == [{"version": "abc1234", "registers": 1, "current": False}]

    same = (await client.get(f"{API}/admin/devices", headers=admin, params={"current": "abc1234"})).json()
    assert same["counts"]["outdated"] == 0
    only = (await client.get(f"{API}/admin/devices", headers=admin, params={"show": "unpaired"})).json()
    assert [d["name"] for d in only["items"]] == ["Back"]
    none = (await client.get(f"{API}/admin/devices", headers=admin, params={"q": "no such shop"})).json()
    assert none["total"] == 0

    # A bad version header is ignored.
    await client.get(
        f"{API}/register",
        headers=bearer(cashier) | {"X-Register-Token": paired["device_token"], "X-App-Version": "<script>"},
    )
    again = (await client.get(f"{API}/admin/devices", headers=admin, params={"show": "online"})).json()
    assert again["items"][0]["app_version"] == "abc1234"


async def test_device_number_is_kept_shown_and_found(client: AsyncClient) -> None:
    owner = await register(client)
    main = (await client.get(f"{API}/branches", headers=bearer(owner))).json()[0]

    async def make(name: str) -> dict[str, str]:
        body = {"name": name, "branch_id": main["id"]}
        made: dict[str, str] = (
            await client.post(f"{API}/registers", headers=bearer(owner), json=body)
        ).json()
        return made

    async def activate(code: str, **device: str) -> None:
        done = await client.post(f"{API}/registers/activate", json={"code": code, **device})
        assert done.status_code == 200, done.text

    front, back, side = await make("Front"), await make("Back"), await make("Side")
    await activate(front["pair_code"], device_serial=" PX100200 ")
    await activate(back["pair_code"], device_serial="9f2c77aa01", device_serial_kind="android_id")
    await activate(side["pair_code"], device_serial="unknown")  # Android's answer without permission

    async def shop() -> dict[str, dict[str, object]]:
        rows = (await client.get(f"{API}/registers", headers=bearer(owner))).json()
        return {r["name"]: r for r in rows}

    seen = await shop()
    assert (seen["Front"]["device_serial"], seen["Front"]["device_serial_kind"]) == ("PX100200", "serial")
    assert seen["Back"]["device_serial_kind"] == "android_id"
    assert seen["Side"]["device_serial"] is None and seen["Side"]["device_serial_kind"] is None

    admin = await admin_headers(client)

    async def search(q: str) -> list[dict[str, object]]:
        page = await client.get(f"{API}/admin/devices", headers=admin, params={"q": q})
        items: list[dict[str, object]] = page.json()["items"]
        return items

    found = await search("px1002")
    assert [d["name"] for d in found] == ["Front"] and found[0]["same_device"] == []

    # The same device set up again as Side: both say so, until Front is unpaired. Its number stays known.
    again = await client.post(f"{API}/registers/{side['id']}/code", headers=bearer(owner))
    await activate(again.json()["pair_code"], device_serial="PX100200")
    twice = {d["name"]: d["same_device"] for d in await search("PX100200")}
    assert twice == {"Front": ["Test Mart · Side"], "Side": ["Test Mart · Front"]}
    await client.post(f"{API}/registers/{front['id']}/unpair", headers=bearer(owner))
    after = {d["name"]: d for d in await search("PX100200")}
    assert not after["Front"]["paired"] and all(d["same_device"] == [] for d in after.values())
    # A new device without a number does not keep the old one's.
    fresh = await client.post(f"{API}/registers/{front['id']}/code", headers=bearer(owner))
    await activate(fresh.json()["pair_code"])
    assert (await shop())["Front"]["device_serial"] is None
