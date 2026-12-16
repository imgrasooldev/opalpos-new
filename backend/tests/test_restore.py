import json
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from httpx import AsyncClient

from app.modules.admin.server_backups import read_status
from tests.test_admin import admin_headers
from tests.test_auth import register
from tests.test_plans import shop

CHECK = "/api/v1/admin/backups/restore/check"
RESTORE = "/api/v1/admin/backups/restore"
ZIP = {"Content-Type": "application/zip"}


async def test_restore_a_deleted_shop(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    owner, business_id = await shop(client)
    await client.post("/api/v1/categories", headers=owner, json={"name": "Disposables"})
    me = (await client.get("/api/v1/auth/me", headers=owner)).json()
    backup = (await client.get(f"/api/v1/admin/businesses/{business_id}/backup", headers=admin)).content

    still_there = (await client.post(CHECK, content=backup, headers={**admin, **ZIP})).json()
    assert still_there["ok"] is False and "still exists" in still_there["problems"][0]

    before = await client.post(
        "/api/v1/auth/login", json={"login": me["username"], "password": "secret-pass-1"}
    )
    assert before.status_code == 200
    assert (await client.delete(f"/api/v1/admin/businesses/{business_id}", headers=admin)).status_code == 204
    report = (await client.post(CHECK, content=backup, headers={**admin, **ZIP})).json()
    assert report["ok"] is True, report
    assert report["people"] == 1 and any("Forgot password" in w for w in report["warnings"])

    wrong = await client.post(RESTORE, params={"confirm": "nope"}, content=backup, headers={**admin, **ZIP})
    assert wrong.status_code == 422 and wrong.json()["error"]["code"] == "confirm"

    done = await client.post(
        RESTORE, params={"confirm": report["slug"]}, content=backup, headers={**admin, **ZIP}
    )
    assert done.status_code == 200, done.text
    assert done.json()["business_id"] == business_id and done.json()["rows"] > 0

    detail = await client.get(f"/api/v1/admin/businesses/{business_id}", headers=admin)
    assert detail.status_code == 200 and detail.json()["name"] == report["name"]
    # No passwords in a backup: the old one no longer works.
    login = await client.post(
        "/api/v1/auth/login", json={"login": me["username"], "password": "secret-pass-1"}
    )
    assert login.status_code == 401
    log = (await client.get("/api/v1/admin/audit-log", headers=admin)).json()
    assert any(e["action"] == "restored_shop" for e in log["items"])

    again = (await client.post(CHECK, content=backup, headers={**admin, **ZIP})).json()
    assert again["ok"] is False


async def test_restore_refuses_clashes_and_bad_files(client: AsyncClient) -> None:
    admin = await admin_headers(client)
    _, business_id = await shop(client)
    backup = (await client.get(f"/api/v1/admin/businesses/{business_id}/backup", headers=admin)).content
    await client.delete(f"/api/v1/admin/businesses/{business_id}", headers=admin)
    await register(client)  # a new shop now uses the same web address and username

    report = (await client.post(CHECK, content=backup, headers={**admin, **ZIP})).json()
    assert report["ok"] is False and any("Already used" in p for p in report["problems"])

    junk = await client.post(CHECK, content=b"not a zip", headers={**admin, **ZIP})
    assert junk.status_code == 422 and junk.json()["error"]["code"] == "not_a_backup"
    full = (await client.get("/api/v1/admin/backups/all", headers=admin)).content
    whole = await client.post(CHECK, content=full, headers={**admin, **ZIP})
    assert whole.json()["error"]["code"] == "not_a_shop_backup"


def test_server_backup_status(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    assert read_status(str(tmp_path / "missing")).available is False

    empty = read_status(str(tmp_path), now)
    assert empty.available and empty.stale and empty.problems == ["No server backup yet."]

    dump = tmp_path / "opalpos-20261216-033000.sql.gz"
    dump.write_bytes(b"x" * 100)
    (tmp_path / "status.json").write_text(
        json.dumps({"offsite": "ok", "offsite_target": "backup:opalpos-backups"})
    )
    good = read_status(str(tmp_path), now)
    assert good.last_bytes == 100 and good.offsite == "ok" and good.problems == [] and not good.stale

    old = time.time() - 30 * 3600
    os.utime(dump, (old, old))
    (tmp_path / "status.json").write_text(json.dumps({"offsite": "failed"}))
    late = read_status(str(tmp_path), now + timedelta(minutes=1))
    assert late.stale and len(late.problems) == 2
