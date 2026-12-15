import io
import json
import zipfile

from httpx import AsyncClient

from tests.test_admin import admin_headers
from tests.test_admin_security import add_admin, auth, login_token
from tests.test_plans import shop


def unzip(content: bytes) -> dict[str, str]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        return {name: archive.read(name).decode() for name in archive.namelist()}


def rows(files: dict[str, str], table: str) -> list[dict[str, object]]:
    return [json.loads(line) for line in files[f"tables/{table}.jsonl"].splitlines()]


async def test_shop_backup_has_only_that_shop_and_no_secrets(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await shop(client)
    other, other_id = await shop(
        client,
        business_name="Other Vapes",
        username="other.owner",
        email="other@example.com",
        phone="2025550188",
    )
    await client.post("/api/v1/categories", headers=owner, json={"name": "Disposables"})
    await client.post("/api/v1/categories", headers=other, json={"name": "Other stuff"})

    response = await client.get(f"/api/v1/admin/businesses/{business_id}/backup", headers=admin)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    assert "opalpos-backup-test-mart-" in response.headers["content-disposition"]
    files = unzip(response.content)

    manifest = json.loads(files["manifest.json"])
    assert manifest["scope"] == "shop" and manifest["business"]["id"] == business_id
    assert "README.txt" in files
    assert [b["id"] for b in rows(files, "businesses")] == [business_id]
    assert [c["name"] for c in rows(files, "categories")] == ["Disposables"]
    users = rows(files, "users")
    assert len(users) == 1 and users[0]["password_hash"] is None and users[0]["pin_hash"] is None
    assert "plans" not in manifest["tables"] and "platform_admins" not in manifest["tables"]
    assert "refresh_tokens" not in manifest["tables"]
    assert other_id not in response.content.decode("latin-1")

    log = (await client.get("/api/v1/admin/audit-log", headers=admin)).json()
    assert any(e["action"] == "downloaded_backup" for e in log["items"])


async def test_full_backup_has_every_shop_for_super_admins_only(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    _, first = await shop(client)
    _, second = await shop(
        client,
        business_name="Other Vapes",
        username="other.owner",
        email="other@example.com",
        phone="2025550188",
    )

    response = await client.get("/api/v1/admin/backups/all", headers=admin)
    assert response.status_code == 200, response.text
    files = unzip(response.content)
    assert json.loads(files["manifest.json"])["scope"] == "all"
    assert {b["id"] for b in rows(files, "businesses")} == {first, second}
    admins = rows(files, "platform_admins")
    assert admins and all(a["password_hash"] is None and a["totp_secret"] is None for a in admins)

    await add_admin("helper@example.com", "support")
    support = auth(await login_token(client, "helper@example.com", "member-pass-123"))
    assert (await client.get("/api/v1/admin/backups/all", headers=support)).status_code == 403
    assert (await client.get(f"/api/v1/admin/businesses/{first}/backup", headers=support)).status_code == 403
