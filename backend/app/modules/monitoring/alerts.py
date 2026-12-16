"""Alerts and the public status page.

Every 5 minutes the worker checks the platform (check_alerts job):
- the web app (app_url/login) and the API (api_check_url) answer;
- emails are being sent, background jobs aren't failing, the disk isn't full;
- server errors: a sudden rise, or a new kind of error.
A problem opens an alert (one per incident): super admins get an in-app notification and an email,
and again when it is resolved. The web app and API must fail twice in a row first, so one slow
answer doesn't wake anyone.

The status page (/status, public) shows each part of the platform now and over 90 days. Its JSON
answers 503 during an outage, so an outside uptime monitor can watch it: when the whole server is
down, nothing here can send an alert.
"""

import asyncio
import shutil
import urllib.error
import urllib.request
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import sms
from app.core.config import get_settings
from app.core.mailer import send_email
from app.modules.admin.models import AdminRole, PlatformAdmin
from app.modules.monitoring.jobs import JOBS
from app.modules.monitoring.models import Alert, EmailLog, ErrorEvent, JobRun, StatusDay
from app.modules.platform.models import PlatformSetting

SETTINGS_KEY = "alerts"
FRESH = timedelta(minutes=15)  # a stored check older than this is "unknown"
UPTIME_DAYS = 90
Level = Literal["ok", "warn", "down"]
Public = Literal["operational", "degraded", "outage", "unknown"]

COMPONENTS: dict[str, str] = {
    "app": "Point of sale app",
    "api": "Server and database",
    "jobs": "Background jobs",
    "email": "Email",
}
ADMIN_TITLES = {
    "app": "The web app is down",
    "api": "The API is down",
    "jobs": "The background worker stopped",
    "email": "Emails are failing",
}
PUBLIC_TITLES = {
    "app": "The point of sale app is not loading",
    "api": "The point of sale app can't reach its server",
    "jobs": "Background jobs are delayed",
    "email": "Emails (sign-in codes, invites) are delayed",
}


def now() -> datetime:
    return datetime.now(UTC)


def _utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


# ---- settings ----


class AlertSettings(BaseModel):
    # Empty: every active super admin.
    email_to: list[EmailStr] = Field(default_factory=list, max_length=20)
    errors_per_15m: int = Field(default=10, ge=1, le=1000)
    email_failures_per_30m: int = Field(default=3, ge=1, le=100)
    # Phones that get an SMS for critical alerts (app, API, worker or email down) and when they end.
    sms_to: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("sms_to")
    @classmethod
    def phones(cls, values: list[str]) -> list[str]:
        out = []
        for value in values:
            number = sms.normalize(value)
            if number is None:
                raise ValueError(f"{value} is not a phone number (US 10 digits, or +country code).")
            out.append(number)
        return out


async def get_alert_settings(session: AsyncSession) -> AlertSettings:
    row = await session.get(PlatformSetting, SETTINGS_KEY)
    return AlertSettings.model_validate(row.value) if row and isinstance(row.value, dict) else AlertSettings()


async def save_alert_settings(
    session: AsyncSession, admin: PlatformAdmin, data: AlertSettings
) -> AlertSettings:
    from app.modules.admin.audit import audit

    row = await session.get(PlatformSetting, SETTINGS_KEY)
    value = data.model_dump(mode="json")
    if row is None:
        session.add(PlatformSetting(key=SETTINGS_KEY, value=value, updated_by=admin.name))
    else:
        row.value = value
        row.updated_by = admin.name
    who = ", ".join(data.email_to) if data.email_to else "all super admins"
    texts = f"; SMS to {', '.join(data.sms_to)}" if data.sms_to else ""
    audit(
        session,
        admin,
        "changed_alerts",
        f"Email to {who}; {data.errors_per_15m} errors / 15 min; "
        f"{data.email_failures_per_30m} failed emails / 30 min{texts}",
    )
    await session.commit()
    return data


async def recipients(session: AsyncSession, settings: AlertSettings | None = None) -> list[str]:
    settings = settings or await get_alert_settings(session)
    if settings.email_to:
        return [str(e) for e in settings.email_to]
    return list(
        await session.scalars(
            select(PlatformAdmin.email).where(
                PlatformAdmin.is_active, PlatformAdmin.role == AdminRole.SuperAdmin.value
            )
        )
    )


# ---- checks ----


def _fetch(url: str) -> tuple[Level, str]:
    request = urllib.request.Request(url, headers={"User-Agent": "OpalPOS status check"})
    started = datetime.now(UTC)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 (our own addresses)
            code = response.status
    except urllib.error.HTTPError as exc:
        code = exc.code
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return "down", f"No answer ({type(exc).__name__})"
    ms = int((datetime.now(UTC) - started).total_seconds() * 1000)
    if code >= 500:
        return "down", f"Answered {code}"
    if ms > 5000:
        return "warn", f"Slow: {ms} ms"
    return "ok", f"Answered in {ms} ms"


async def check_url(url: str) -> tuple[Level, str]:
    return await asyncio.to_thread(_fetch, url)


async def _database(session: AsyncSession) -> tuple[Level, str]:
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        return "down", f"Database not answering ({type(exc).__name__})"
    return "ok", "Answering"


async def _jobs(session: AsyncSession, at: datetime) -> tuple[Level, str, list[str]]:
    rows = {row.name: row for row in await session.scalars(select(JobRun))}
    beat = rows.get("heartbeat")
    last = _utc(beat.last_finished_at) if beat else None
    if last is None or at - last > timedelta(seconds=JOBS["heartbeat"][1] * 3):
        return "down", "The background worker stopped", []
    failing = [name for name, row in rows.items() if name in JOBS and row.last_ok is False]
    if failing:
        return "warn", f"{len(failing)} job(s) failed last time", failing
    return "ok", "Running", []


async def _email(session: AsyncSession, at: datetime, threshold: int) -> tuple[Level, str]:
    since = at - timedelta(minutes=30)
    failed = await session.scalar(
        select(func.count())
        .select_from(EmailLog)
        .where(EmailLog.status == "failed", EmailLog.created_at >= since)
    )
    sent = await session.scalar(
        select(func.count())
        .select_from(EmailLog)
        .where(EmailLog.status == "sent", EmailLog.created_at >= since)
    )
    if not failed:
        return "ok", "Sending"
    last_error = await session.scalar(
        select(EmailLog.error)
        .where(EmailLog.status == "failed", EmailLog.created_at >= since)
        .order_by(EmailLog.created_at.desc())
        .limit(1)
    )
    level: Level = "down" if failed >= threshold else "warn" if failed > (sent or 0) else "ok"
    return level, f"{failed} failed in 30 min: {(last_error or '')[:200]}"


async def current(session: AsyncSession, *, live_urls: bool) -> dict[str, tuple[Level | None, str]]:
    """Each component's status now. live_urls: call the web app and API (the worker does)."""
    settings = get_settings()
    alert = await get_alert_settings(session)
    at = now()
    out: dict[str, tuple[Level | None, str]] = {}
    if live_urls:
        out["app"] = (
            await check_url(f"{settings.app_url}/login") if settings.app_domain else (None, "Not checked")
        )
        out["api"] = (
            await check_url(settings.api_check_url) if settings.api_check_url else await _database(session)
        )
    else:
        latest = await session.get(StatusDay, ("app", at.date()))
        fresh = latest and latest.last_at and at - (_utc(latest.last_at) or at) < FRESH
        stored: Level | None = None
        if latest and fresh and latest.last_status in ("ok", "warn", "down"):
            stored = latest.last_status  # type: ignore[assignment]
        out["app"] = (stored, (latest.last_detail or "") if latest and stored else "Not checked")
        out["api"] = await _database(session)
    level, detail, _ = await _jobs(session, at)
    out["jobs"] = (level, detail)
    out["email"] = await _email(session, at, alert.email_failures_per_30m)
    return out


async def _record(
    session: AsyncSession, component: str, level: Level, detail: str, at: datetime
) -> Level | None:
    """Add one check to today's row; returns the status of the check before this one."""
    row = await session.get(StatusDay, (component, at.date()))
    if row is None:
        yesterday = await session.get(StatusDay, (component, at.date() - timedelta(days=1)))
        before = yesterday.last_status if yesterday else None
        row = StatusDay(component=component, day=at.date(), checks=0, ok=0, worst="ok")
        session.add(row)
    else:
        before = row.last_status
    rank = {"ok": 0, "warn": 1, "down": 2}
    row.checks += 1
    row.ok += 1 if level != "down" else 0
    row.worst = level if rank[level] > rank.get(row.worst, 0) else row.worst
    row.last_status, row.last_detail, row.last_at = level, detail[:300], at
    return before  # type: ignore[return-value]


# ---- alert rules ----

Found = dict[str, tuple[str, str, str | None, str | None]]  # key -> (level, title, detail, public title)


async def _error_rules(session: AsyncSession, at: datetime, settings: AlertSettings) -> Found:
    found: Found = {}
    recent = await session.scalar(
        select(func.count())
        .select_from(ErrorEvent)
        .where(ErrorEvent.created_at >= at - timedelta(minutes=15))
    )
    if recent and recent >= settings.errors_per_15m:
        found["errors_spike"] = ("warning", f"{recent} server errors in 15 minutes", None, None)
    # A kind of error never seen before (first seen in the last 10 minutes), at most 5 at a time.
    first_seen = (
        select(ErrorEvent.fingerprint, func.min(ErrorEvent.created_at).label("first"))
        .group_by(ErrorEvent.fingerprint)
        .subquery()
    )
    new = await session.execute(
        select(ErrorEvent.fingerprint, ErrorEvent.error_type, ErrorEvent.route)
        .join(first_seen, first_seen.c.fingerprint == ErrorEvent.fingerprint)
        .where(first_seen.c.first >= at - timedelta(minutes=10))
        .distinct()
        .limit(5)
    )
    for fingerprint, kind, route in new.all():
        found[f"new_error:{fingerprint}"] = ("warning", f"New server error: {kind} on {route}", None, None)
    return found


async def _still_happening(session: AsyncSession, key: str, at: datetime) -> bool:
    """A new-error alert stays open while the error keeps happening (within the hour)."""
    fingerprint = key.split(":", 1)[1]
    last = await session.scalar(
        select(func.max(ErrorEvent.created_at)).where(ErrorEvent.fingerprint == fingerprint)
    )
    return bool(last and at - (_utc(last) or at) < timedelta(hours=1))


def _disk() -> tuple[str, str] | None:
    usage = shutil.disk_usage("/")
    free = usage.free / usage.total * 100
    if free < 5:
        return "critical", f"Server disk almost full: {free:.0f}% free"
    if free < 10:
        return "warning", f"Server disk getting full: {free:.0f}% free"
    return None


async def run_checks(session: AsyncSession) -> str:
    """The check_alerts job."""
    at = now()
    settings = await get_alert_settings(session)
    found: Found = {}
    statuses = await current(session, live_urls=True)
    for component, (level, detail) in statuses.items():
        if level is None:
            continue
        before = await _record(session, component, level, detail, at)
        needs_twice = component in ("app", "api")
        if level == "down" and (not needs_twice or before == "down"):
            found[f"{component}_down"] = (
                "critical",
                ADMIN_TITLES[component],
                detail,
                PUBLIC_TITLES[component],
            )
    _, _, failing = await _jobs(session, at)
    for name in failing:
        row = await session.get(JobRun, name)
        found[f"job_failed:{name}"] = (
            "warning",
            f"Job failed: {JOBS[name][0]}",
            row.last_detail if row else None,
            None,
        )
    found.update(await _error_rules(session, at, settings))
    disk = _disk()
    if disk:
        found["disk_low"] = (disk[0], disk[1], None, None)

    opened, resolved = await _sync(session, found, at)
    await session.commit()
    if opened or resolved:
        await _tell(session, opened, resolved, settings)
    return f"{len(found)} active, {len(opened)} new, {len(resolved)} resolved"


async def _sync(session: AsyncSession, found: Found, at: datetime) -> tuple[list[Alert], list[Alert]]:
    open_alerts = {a.key: a for a in await session.scalars(select(Alert).where(Alert.resolved_at.is_(None)))}
    opened: list[Alert] = []
    for key, (level, title, detail, public_title) in found.items():
        alert = open_alerts.pop(key, None)
        if alert is None:
            alert = Alert(
                key=key,
                level=level,
                title=title[:200],
                detail=(detail or "")[:1000] or None,
                public_title=public_title,
                opened_at=at,
                last_seen_at=at,
            )
            session.add(alert)
            opened.append(alert)
        else:
            alert.last_seen_at, alert.level = at, level
            alert.detail = (detail or "")[:1000] or alert.detail
    resolved: list[Alert] = []
    for key, alert in open_alerts.items():
        if key.startswith("new_error:") and await _still_happening(session, key, at):
            continue
        alert.resolved_at = at
        resolved.append(alert)
    await session.flush()
    return opened, resolved


def _when(value: datetime) -> str:
    return f"{_utc(value):%b %d, %H:%M} UTC"


def _duration(start: datetime, end: datetime) -> str:
    minutes = max(1, int(((_utc(end) or end) - (_utc(start) or start)).total_seconds() // 60))
    return f"{minutes} min" if minutes < 120 else f"{minutes // 60} h {minutes % 60} min"


async def _tell(
    session: AsyncSession, opened: list[Alert], resolved: list[Alert], settings: AlertSettings
) -> None:
    from app.modules.notifications.service import notify_admins

    link = "/admin/alerts"
    for alert in opened:
        await notify_admins(
            session,
            (AdminRole.SuperAdmin,),
            kind="alert",
            level="warning",  # notifications are info or warning
            title=alert.title,
            body=alert.detail,
            link=link,
            key=f"alert-open-{alert.id}",
        )
    for alert in resolved:
        await notify_admins(
            session,
            (AdminRole.SuperAdmin,),
            kind="alert",
            level="info",
            title=f"Resolved: {alert.title}",
            body=f"Lasted {_duration(alert.opened_at, alert.resolved_at or now())}.",
            link=link,
            key=f"alert-resolved-{alert.id}",
        )
    await session.commit()
    to = await recipients(session, settings)
    url = f"{get_settings().app_url}{link}"
    for alert in opened:
        label = "CRITICAL" if alert.level == "critical" else "Warning"
        body = (
            f"{label}: {alert.title}\n\n"
            + (f"Details: {alert.detail}\n\n" if alert.detail else "")
            + f"Started: {_when(alert.opened_at)}\n\nSee it in OpalPOS Admin:\n\n  {url}\n\n"
            "You'll get another email when it's resolved.\n\nOpalPOS monitoring"
        )
        for address in to:
            await send_email(address, f"[OpalPOS alert] {alert.title}", body)
    for alert in resolved:
        body = (
            f"Resolved: {alert.title}\n\n"
            f"Started: {_when(alert.opened_at)}\nResolved: {_when(alert.resolved_at or now())}\n"
            f"Lasted: {_duration(alert.opened_at, alert.resolved_at or now())}\n\nOpalPOS monitoring"
        )
        for address in to:
            await send_email(address, f"[OpalPOS resolved] {alert.title}", body)
    # SMS: critical only, short.
    for alert in opened:
        if alert.level == "critical":
            for phone in settings.sms_to:
                await sms.send_sms(
                    phone, f"OpalPOS ALERT: {alert.title}. Since {_when(alert.opened_at)}. {url}"
                )
    for alert in resolved:
        if alert.level == "critical":
            for phone in settings.sms_to:
                await sms.send_sms(
                    phone,
                    f"OpalPOS resolved: {alert.title} "
                    f"(lasted {_duration(alert.opened_at, alert.resolved_at or now())}).",
                )


async def send_test(session: AsyncSession, admin: PlatformAdmin) -> list[str]:
    from app.modules.admin.audit import audit
    from app.modules.notifications.service import notify_admins

    to = await recipients(session)
    await notify_admins(
        session,
        (AdminRole.SuperAdmin,),
        kind="alert",
        title="Test alert",
        body=f"Sent by {admin.name}. Alerts reach you here and by email.",
        link="/admin/alerts",
    )
    audit(session, admin, "sent_test_alert", ", ".join(to))
    await session.commit()
    for address in to:
        await send_email(
            address,
            "[OpalPOS alert] Test alert",
            f"This is a test alert sent by {admin.name} from OpalPOS Admin.\n\n"
            "Real alerts look like this: what's wrong, since when, and a link to Admin -> Alerts.\n\n"
            "OpalPOS monitoring",
        )
    for phone in (await get_alert_settings(session)).sms_to:
        await sms.send_sms(phone, f"OpalPOS test alert from {admin.name}. Critical alerts come here by SMS.")
    return to


# ---- admin page ----


class AlertOut(BaseModel):
    id: str
    key: str
    level: str
    title: str
    detail: str | None
    public: bool
    opened_at: datetime
    last_seen_at: datetime
    resolved_at: datetime | None


class ComponentNow(BaseModel):
    key: str
    label: str
    status: Public
    detail: str


class AlertsPage(BaseModel):
    open: list[AlertOut]
    recent: list[AlertOut]
    components: list[ComponentNow]
    settings: AlertSettings
    sends_to: list[str]
    last_check_at: datetime | None


def _out(alert: Alert) -> AlertOut:
    return AlertOut(
        id=str(alert.id),
        key=alert.key,
        level=alert.level,
        title=alert.title,
        detail=alert.detail,
        public=bool(alert.public_title),
        opened_at=_utc(alert.opened_at) or now(),
        last_seen_at=_utc(alert.last_seen_at) or now(),
        resolved_at=_utc(alert.resolved_at),
    )


PUBLIC_OF: dict[Level | None, Public] = {
    "ok": "operational",
    "warn": "degraded",
    "down": "outage",
    None: "unknown",
}


async def alerts_page(session: AsyncSession) -> AlertsPage:
    open_rows = await session.scalars(
        select(Alert).where(Alert.resolved_at.is_(None)).order_by(Alert.opened_at.desc())
    )
    recent = await session.scalars(
        select(Alert).where(Alert.resolved_at.is_not(None)).order_by(Alert.opened_at.desc()).limit(50)
    )
    statuses = await current(session, live_urls=False)
    run = await session.get(JobRun, "check_alerts")
    settings = await get_alert_settings(session)
    return AlertsPage(
        open=[_out(a) for a in open_rows],
        recent=[_out(a) for a in recent],
        components=[
            ComponentNow(key=k, label=COMPONENTS[k], status=PUBLIC_OF[level], detail=detail)
            for k, (level, detail) in statuses.items()
        ],
        settings=settings,
        sends_to=await recipients(session, settings),
        last_check_at=_utc(run.last_finished_at) if run else None,
    )


# ---- public status page ----


class StatusDayOut(BaseModel):
    day: date
    status: Literal["operational", "degraded", "outage", "none"]


class ComponentStatus(BaseModel):
    key: str
    label: str
    status: Public
    uptime: float | None  # percent over the days shown
    days: list[StatusDayOut]


class Incident(BaseModel):
    title: str
    started_at: datetime
    resolved_at: datetime | None


class PublicStatus(BaseModel):
    overall: Literal["operational", "degraded", "outage"]
    updated_at: datetime
    components: list[ComponentStatus]
    incidents: list[Incident]


def _day_status(row: StatusDay | None) -> Literal["operational", "degraded", "outage", "none"]:
    if row is None or not row.checks:
        return "none"
    ratio = row.ok / row.checks
    return "operational" if ratio >= 0.999 else "degraded" if ratio >= 0.97 else "outage"


async def public_status(session: AsyncSession) -> PublicStatus:
    at = now()
    first = at.date() - timedelta(days=UPTIME_DAYS - 1)
    rows = await session.scalars(select(StatusDay).where(StatusDay.day >= first))
    by: dict[tuple[str, date], StatusDay] = {(r.component, r.day): r for r in rows}
    statuses = await current(session, live_urls=False)
    components = []
    for key, label in COMPONENTS.items():
        days = [first + timedelta(days=i) for i in range(UPTIME_DAYS)]
        mine = [by.get((key, d)) for d in days]
        checks = sum(r.checks for r in mine if r)
        ok = sum(r.ok for r in mine if r)
        components.append(
            ComponentStatus(
                key=key,
                label=label,
                status=PUBLIC_OF[statuses[key][0]],
                uptime=round(ok * 100 / checks, 2) if checks else None,
                days=[StatusDayOut(day=d, status=_day_status(r)) for d, r in zip(days, mine, strict=True)],
            )
        )
    incidents = await session.scalars(
        select(Alert)
        .where(Alert.public_title.is_not(None), Alert.opened_at >= at - timedelta(days=14))
        .order_by(Alert.opened_at.desc())
        .limit(20)
    )
    # A major outage is when shops can't sell: the app or its server is down. Jobs or email down: degraded.
    core = {c.key: c.status for c in components}
    overall: Literal["operational", "degraded", "outage"] = (
        "outage"
        if "outage" in (core["app"], core["api"])
        else "degraded"
        if any(c.status in ("outage", "degraded") for c in components)
        else "operational"
    )
    return PublicStatus(
        overall=overall,
        updated_at=at,
        components=components,
        incidents=[
            Incident(
                title=a.public_title or "",
                started_at=_utc(a.opened_at) or at,
                resolved_at=_utc(a.resolved_at),
            )
            for a in incidents
        ],
    )
