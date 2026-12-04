"""Builds the SaaS admin Monitoring page: health checks, traffic, jobs, shop activity, errors."""

import asyncio
import os
import shutil
import statistics
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import Select, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import monitoring
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.admin.models import AdminAction, PlatformAdmin
from app.modules.auth.models import RefreshToken, User
from app.modules.business.models import Business
from app.modules.monitoring.jobs import JOBS
from app.modules.monitoring.models import ErrorEvent, ErrorFix, JobRun
from app.modules.monitoring.schemas import (
    Check,
    DormantShop,
    ErrorDetail,
    ErrorGroup,
    ErrorOccurrence,
    JobOut,
    Monitoring,
    ShopActivity,
    Status,
    Traffic,
    TrafficMinute,
)

RANK: dict[Status, int] = {"ok": 0, "warn": 1, "down": 2}
DORMANT_DAYS = 14
VERSION = os.environ.get("APP_VERSION", "dev")


def _aware(value: datetime | None) -> datetime | None:
    """SQLite gives back naive datetimes; treat them as UTC."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


async def _database(session: AsyncSession) -> Check:
    started = time.perf_counter()
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        return Check(key="database", label="Database", status="down", detail=type(exc).__name__)
    ms = round((time.perf_counter() - started) * 1000, 1)
    return Check(
        key="database",
        label="Database",
        status="ok" if ms < 200 else "warn",
        detail="Responding" if ms < 200 else "Slow to respond",
        latency_ms=ms,
    )


async def _redis() -> Check:
    import redis.asyncio as redis

    client = redis.from_url(get_settings().redis_url, socket_connect_timeout=1, socket_timeout=1)
    started = time.perf_counter()
    try:
        await asyncio.wait_for(client.ping(), timeout=2)
    except Exception:  # noqa: BLE001
        return Check(
            key="redis",
            label="Redis (jobs queue)",
            status="down",
            detail="Not reachable; background jobs stop",
        )
    finally:
        await client.aclose()
    ms = round((time.perf_counter() - started) * 1000, 1)
    return Check(key="redis", label="Redis (jobs queue)", status="ok", detail="Responding", latency_ms=ms)


def _disk() -> Check:
    usage = shutil.disk_usage(os.getcwd())
    free = usage.free / usage.total * 100
    status: Status = "ok" if free >= 15 else "warn" if free >= 5 else "down"
    return Check(
        key="disk",
        label="Server disk",
        status=status,
        detail=f"{free:.0f}% free ({usage.free / 1024**3:.1f} GB of {usage.total / 1024**3:.0f} GB)",
    )


def _email() -> Check:
    if get_settings().smtp_host:
        return Check(key="email", label="Email (SMTP)", status="ok", detail="Set up")
    return Check(
        key="email",
        label="Email (SMTP)",
        status="warn",
        detail="Not set up: reset codes only go to the API log",
    )


def _error_tracking() -> Check:
    if get_settings().sentry_dsn:
        return Check(key="sentry", label="Sentry", status="ok", detail="Errors are also sent to Sentry")
    return Check(key="sentry", label="Sentry", status="ok", detail="Not set up; errors are kept here only")


async def _jobs(session: AsyncSession, now: datetime) -> list[JobOut]:
    rows = {row.name: row for row in await session.scalars(select(JobRun))}
    out = []
    for name, (label, every) in JOBS.items():
        row = rows.get(name)
        last = _aware(row.last_finished_at) if row else None
        status: Status
        if last is None or row is None:
            status = "down"
        elif row.last_ok is False:
            status = "down"
        elif (now - last).total_seconds() > every * 2.5:
            status = "warn"
        else:
            status = "ok"
        out.append(
            JobOut(
                name=name,
                label=label,
                status=status,
                every_seconds=every,
                last_run_at=last,
                last_ok=row.last_ok if row else None,
                detail=row.last_detail if row else "Never ran: is the worker running?",
                runs=row.runs if row else 0,
                failures=row.failures if row else 0,
            )
        )
    return out


def _worker_check(jobs: list[JobOut]) -> Check:
    beat = next(job for job in jobs if job.name == "heartbeat")
    if beat.last_run_at is None:
        return Check(key="worker", label="Background worker", status="down", detail="No heartbeat yet")
    minutes = int((datetime.now(UTC) - beat.last_run_at).total_seconds() // 60)
    if beat.status == "ok":
        return Check(
            key="worker", label="Background worker", status="ok", detail=f"Heartbeat {minutes} min ago"
        )
    return Check(
        key="worker", label="Background worker", status="down", detail=f"Last heartbeat {minutes} min ago"
    )


def _traffic() -> Traffic:
    now = datetime.now(UTC)
    minutes = monitoring.stats.last_hour()
    durations = sorted(d for _, bucket in minutes for d in bucket.durations)
    p95 = durations[min(len(durations) - 1, int(len(durations) * 0.95))] if durations else None
    return Traffic(
        started_at=monitoring.STARTED_AT,
        uptime_seconds=int((now - monitoring.STARTED_AT).total_seconds()),
        requests_1h=sum(bucket.requests for _, bucket in minutes),
        errors_1h=sum(bucket.errors for _, bucket in minutes),
        avg_ms=round(statistics.fmean(durations), 1) if durations else None,
        p95_ms=round(p95, 1) if p95 is not None else None,
        minutes=[
            TrafficMinute(minute=datetime.fromtimestamp(m * 60, UTC), requests=b.requests, errors=b.errors)
            for m, b in minutes
        ],
    )


async def _shops(session: AsyncSession, now: datetime) -> ShopActivity:
    """Activity comes from sign-in tokens: one is made at login and every refresh (~15 min of use)."""
    day, week = now - timedelta(days=1), now - timedelta(days=7)

    async def count(query: Select[int]) -> int:
        return await session.scalar(query) or 0

    def shops_since(since: datetime) -> Select[int]:
        return (
            select(func.count(func.distinct(User.business_id)))
            .join(RefreshToken, RefreshToken.user_id == User.id)
            .where(RefreshToken.created_at >= since)
        )

    last_seen = (
        select(User.business_id, func.max(RefreshToken.created_at).label("last_seen_at"))
        .join(RefreshToken, RefreshToken.user_id == User.id)
        .group_by(User.business_id)
        .subquery()
    )
    cutoff = now - timedelta(days=DORMANT_DAYS)
    dormant_rows = await session.execute(
        select(Business.id, Business.name, last_seen.c.last_seen_at, Business.created_at)
        .join(last_seen, last_seen.c.business_id == Business.id, isouter=True)
        .where(
            Business.is_active,
            Business.created_at < cutoff,
            (last_seen.c.last_seen_at.is_(None)) | (last_seen.c.last_seen_at < cutoff),
        )
        .order_by(last_seen.c.last_seen_at.asc().nulls_first())
        .limit(10)
    )
    return ShopActivity(
        shops_active_24h=await count(shops_since(day)),
        shops_active_7d=await count(shops_since(week)),
        users_active_24h=await count(
            select(func.count(func.distinct(RefreshToken.user_id))).where(RefreshToken.created_at >= day)
        ),
        signed_in_devices=await count(
            select(func.count(RefreshToken.id)).where(
                RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > now
            )
        ),
        owner_sessions_30m=await count(
            select(func.count(AdminAction.id)).where(
                AdminAction.action == "opened_as_owner",
                AdminAction.created_at >= now - timedelta(minutes=get_settings().impersonation_minutes),
            )
        ),
        dormant=[
            DormantShop(
                id=r.id, name=r.name, last_seen_at=_aware(r.last_seen_at), created_at=_aware(r.created_at)
            )
            for r in dormant_rows
        ],
    )


async def overview(session: AsyncSession) -> Monitoring:
    now = datetime.now(UTC)
    jobs = await _jobs(session, now)
    checks = [
        await _database(session),
        await _redis(),
        _worker_check(jobs),
        _disk(),
        _email(),
        _error_tracking(),
    ]
    locked = await session.scalar(
        select(func.count(PlatformAdmin.id)).where(PlatformAdmin.locked_until > now)
    )
    if locked:
        checks.append(
            Check(
                key="admin_lockouts",
                label="Admin logins",
                status="warn",
                detail=f"{locked} admin account(s) locked after wrong passwords",
            )
        )
    groups = await error_groups(session, days=1, include_fixed=False)
    errors_24h = sum(group.count for group in groups)
    worst = max([c.status for c in checks] + [j.status for j in jobs], key=RANK.__getitem__)
    if groups and worst == "ok":
        worst = "warn"
    return Monitoring(
        status=worst,
        checked_at=now,
        environment=get_settings().app_env,
        version=VERSION,
        checks=checks,
        traffic=_traffic(),
        jobs=jobs,
        shops=await _shops(session, now),
        errors_24h=errors_24h,
        open_error_groups=len(groups),
    )


async def error_groups(
    session: AsyncSession, days: int = 7, include_fixed: bool = False, fingerprint: str | None = None
) -> list[ErrorGroup]:
    since = datetime.now(UTC) - timedelta(days=days)
    query = (
        select(
            ErrorEvent.fingerprint,
            func.count(ErrorEvent.id).label("count"),
            func.count(func.distinct(ErrorEvent.business_id)).label("shops"),
            func.min(ErrorEvent.created_at).label("first_seen"),
            func.max(ErrorEvent.created_at).label("last_seen"),
        )
        .where(ErrorEvent.created_at >= since)
        .group_by(ErrorEvent.fingerprint)
        .order_by(func.max(ErrorEvent.created_at).desc())
        .limit(100)
    )
    if fingerprint:
        query = query.where(ErrorEvent.fingerprint == fingerprint)
    rows = (await session.execute(query)).all()
    fixes = {
        fix.fingerprint: _aware(fix.fixed_at)
        for fix in await session.scalars(
            select(ErrorFix).where(ErrorFix.fingerprint.in_([r.fingerprint for r in rows]))
        )
    }
    out = []
    for row in rows:
        last_seen = _aware(row.last_seen)
        fixed_at = fixes.get(row.fingerprint)
        fixed = fixed_at is not None and last_seen is not None and last_seen <= fixed_at
        if fixed and not include_fixed:
            continue
        latest = await session.scalar(
            select(ErrorEvent)
            .where(ErrorEvent.fingerprint == row.fingerprint)
            .order_by(ErrorEvent.created_at.desc())
            .limit(1)
        )
        assert latest is not None
        out.append(
            ErrorGroup(
                fingerprint=row.fingerprint,
                error_type=latest.error_type,
                message=latest.message,
                method=latest.method,
                route=latest.route,
                count=row.count,
                shops_affected=row.shops,
                first_seen=_aware(row.first_seen),
                last_seen=last_seen,
                fixed=fixed,
            )
        )
    return out


async def error_detail(session: AsyncSession, fingerprint: str) -> ErrorDetail:
    groups = await error_groups(session, days=3650, include_fixed=True, fingerprint=fingerprint)
    if not groups:
        raise AppError(404, "not_found", "Error not found.")
    events = list(
        await session.scalars(
            select(ErrorEvent)
            .where(ErrorEvent.fingerprint == fingerprint)
            .order_by(ErrorEvent.created_at.desc())
            .limit(25)
        )
    )
    names = {
        b.id: b.name
        for b in await session.scalars(
            select(Business).where(Business.id.in_({e.business_id for e in events if e.business_id}))
        )
    }
    return ErrorDetail(
        group=groups[0],
        traceback=events[0].traceback,
        occurrences=[
            ErrorOccurrence(
                id=e.id,
                created_at=_aware(e.created_at),
                method=e.method,
                path=e.path,
                business_id=e.business_id,
                business_name=names.get(e.business_id) if e.business_id else None,
                user_id=e.user_id,
                admin_id=e.admin_id,
            )
            for e in events
        ],
    )


async def mark_fixed(session: AsyncSession, admin: PlatformAdmin, fingerprint: str) -> None:
    exists = await session.scalar(select(ErrorEvent.id).where(ErrorEvent.fingerprint == fingerprint).limit(1))
    if exists is None:
        raise AppError(404, "not_found", "Error not found.")
    fix = await session.get(ErrorFix, fingerprint)
    if fix is None:
        fix = ErrorFix(fingerprint=fingerprint)
        session.add(fix)
    fix.fixed_at = datetime.now(UTC)
    fix.fixed_by = admin.id
    await session.commit()
