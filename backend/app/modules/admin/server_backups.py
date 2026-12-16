"""The nightly server backups (infra/backup.sh): when the last one ran, and the off-site copy.

backup.sh writes status.json next to the files; the API reads that folder (mounted read-only).
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.admin.models import AdminRole

STALE_AFTER = timedelta(hours=26)
Offsite = Literal["ok", "failed", "off", "unknown"]


class BackupFile(BaseModel):
    name: str
    bytes: int
    made_at: datetime


class ServerBackups(BaseModel):
    available: bool  # the folder is there (not on a laptop / in tests)
    keep_days: int
    last_at: datetime | None = None
    last_file: str | None = None
    last_bytes: int | None = None
    offsite: Offsite = "unknown"
    offsite_target: str | None = None
    offsite_at: datetime | None = None
    stale: bool = False
    problems: list[str] = []
    files: list[BackupFile] = []


def _time(value: object) -> datetime | None:
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=UTC)


def read_status(folder: str | None = None, now: datetime | None = None) -> ServerBackups:
    settings = get_settings()
    path = Path(folder or settings.backup_dir)
    now = now or datetime.now(UTC)
    out = ServerBackups(available=path.is_dir(), keep_days=settings.backup_keep_days)
    if not out.available:
        return out
    files = sorted(path.glob("opalpos-*.sql.gz"), key=lambda f: f.stat().st_mtime, reverse=True)
    out.files = [
        BackupFile(
            name=f.name, bytes=f.stat().st_size, made_at=datetime.fromtimestamp(f.stat().st_mtime, UTC)
        )
        for f in files[:30]
    ]
    if out.files:
        out.last_at, out.last_file, out.last_bytes = (
            out.files[0].made_at,
            out.files[0].name,
            out.files[0].bytes,
        )
    try:
        status = json.loads((path / "status.json").read_text())
    except OSError, ValueError:
        status = {}
    if isinstance(status, dict):
        offsite = status.get("offsite")
        out.offsite = offsite if offsite in ("ok", "failed", "off") else "unknown"
        out.offsite_target = status.get("offsite_target") or None
        out.offsite_at = _time(status.get("offsite_at")) if status.get("offsite_at") else None
    out.stale = out.last_at is None or now - out.last_at > STALE_AFTER
    if out.last_at is None:
        out.problems.append("No server backup yet.")
    elif out.stale:
        hours = int((now - out.last_at).total_seconds() // 3600)
        out.problems.append(
            f"The last server backup is {hours} hours old. It should run every night at 03:30 UTC."
        )
    if out.offsite == "failed":
        out.problems.append("The last off-site copy failed. Backups are only on this server.")
    elif out.offsite == "off":
        out.problems.append("No off-site copy: backups are only on this server. Set up OVH Object Storage.")
    return out


async def alert_if_needed(session: AsyncSession) -> str:
    """Job: tell super admins (once a day) when backups are late or not copied off the server."""
    from app.modules.notifications.service import notify_admins

    status = read_status()
    if not status.available:
        return "No backup folder here"
    if not status.problems:
        return "Backups OK"
    day = datetime.now(UTC).date().isoformat()
    sent = await notify_admins(
        session,
        (AdminRole.SuperAdmin,),
        kind="backup",
        level="warning",
        title="Server backups need a look",
        body=" ".join(status.problems),
        link="/admin/backups",
        key=f"backup-problem-{day}",
    )
    await session.commit()
    return f"{len(status.problems)} problem(s), told {sent} admin(s)"
