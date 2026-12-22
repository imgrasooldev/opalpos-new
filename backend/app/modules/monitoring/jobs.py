"""Run a background job and record how it went in job_runs (shown on the Monitoring page)."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.modules.monitoring.models import ErrorEvent, JobRun

# name -> (label, how often beat runs it, in seconds). Keep in step with app.worker beat_schedule.
JOBS: dict[str, tuple[str, int]] = {
    "heartbeat": ("Worker heartbeat", 300),
    "delete_admin_temp_data": ("Delete admin test data", 600),
    "delete_old_errors": ("Delete old error reports", 86400),
    "expire_trials": ("End finished free trials", 3600),
    "remind_trials_ending": ("Remind shops their trial ends soon", 21600),
    "delete_old_notifications": ("Delete old read notifications", 86400),
    "enforce_overdue": ("Overdue bills: payment due, reminders, block", 3600),
    "delete_closed_shops": ("Delete shops whose deletion date has passed", 86400),
    "delete_old_logins": ("Delete old login history", 86400),
    "check_backups": ("Check server backups and the off-site copy", 21600),
    "check_alerts": ("Check the platform and send alerts", 300),
    "privacy_tasks": ("Privacy: old survey answers and requests, due-date reminders", 86400),
    "staff_transfers": ("Make staff transfers whose date has come", 3600),
    "stock_alerts": ("Stock alerts: ran out, low, expiring (morning summary)", 3600),
    "close_drawers": ("End cash drawers left open overnight", 300),
}
ERROR_KEEP_DAYS = 30


async def _row(session: AsyncSession, name: str) -> JobRun:
    row = await session.get(JobRun, name)
    if row is None:
        row = JobRun(name=name, runs=0, failures=0)
        session.add(row)
    return row


async def run_recorded[T](
    name: str,
    work: Callable[[AsyncSession], Awaitable[T]],
    maker: async_sessionmaker[AsyncSession] | None = None,
) -> T:
    engine = None
    if maker is None:
        # A fresh engine for this event loop (Celery runs each task with asyncio.run).
        import app.models  # noqa: F401

        engine = create_async_engine(get_settings().database_url)
        maker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with maker() as session:
            row = await _row(session, name)
            row.last_started_at = datetime.now(UTC)
            await session.commit()
        try:
            async with maker() as session:
                result = await work(session)
        except Exception as exc:
            await _finish(maker, name, ok=False, detail=f"{type(exc).__name__}: {exc}")
            raise
        await _finish(maker, name, ok=True, detail="" if result is None else str(result))
        return result
    finally:
        if engine is not None:
            await engine.dispose()


async def _finish(maker: async_sessionmaker[AsyncSession], name: str, *, ok: bool, detail: str) -> None:
    async with maker() as session:
        row = await _row(session, name)
        row.last_finished_at = datetime.now(UTC)
        row.last_ok = ok
        row.last_detail = detail[:500]
        row.runs = (row.runs or 0) + 1
        if not ok:
            row.failures = (row.failures or 0) + 1
        await session.commit()


async def heartbeat(_: AsyncSession) -> str:
    return "Worker is running"


async def delete_admin_temp_data(session: AsyncSession) -> str:
    from app.core.admin_temp import delete_expired_admin_rows

    return f"Deleted {await delete_expired_admin_rows(session)} rows"


async def delete_old_errors(session: AsyncSession) -> str:
    from app.modules.monitoring.emails import delete_old
    from app.modules.privacy.retention import get_retention

    keep = await get_retention(session)
    cutoff = datetime.now(UTC) - timedelta(days=keep.error_report_days)
    result = await session.execute(delete(ErrorEvent).where(ErrorEvent.created_at < cutoff))
    emails = await delete_old(session)
    await session.commit()
    return (
        f"Deleted {result.rowcount or 0} error reports older than {keep.error_report_days} days"  # type: ignore[attr-defined]
        f" and {emails} email / SMS log rows older than {keep.email_log_days} days"
    )


async def expire_trials(session: AsyncSession) -> str:
    from app.modules.billing.service import expire_trials as expire

    return f"Ended {await expire(session)} trials"


async def remind_trials_ending(session: AsyncSession) -> str:
    from app.modules.billing.service import remind_trials_ending as remind

    return f"Sent {await remind(session)} reminders"


async def delete_old_notifications(session: AsyncSession) -> str:
    from app.modules.notifications.service import delete_old

    return f"Deleted {await delete_old(session)} read notifications"


async def enforce_overdue(session: AsyncSession) -> str:
    from app.modules.billing.invoices import enforce_overdue as enforce

    return await enforce(session)


async def delete_closed_shops(session: AsyncSession) -> str:
    from app.modules.admin.service import delete_due_shops

    return f"Deleted {await delete_due_shops(session)} shops"


async def delete_old_logins(session: AsyncSession) -> str:
    from app.modules.auth.logins import prune

    return f"Deleted {await prune(session)} old logins"


async def check_backups(session: AsyncSession) -> str:
    from app.modules.admin.server_backups import alert_if_needed

    return await alert_if_needed(session)


async def check_alerts(session: AsyncSession) -> str:
    from app.modules.monitoring.alerts import run_checks

    return await run_checks(session)


async def privacy_tasks(session: AsyncSession) -> str:
    from app.modules.privacy.service import daily

    return await daily(session)


async def staff_transfers(session: AsyncSession) -> str:
    from app.modules.staff.service import apply_due

    return await apply_due(session)


async def stock_alerts(session: AsyncSession) -> str:
    from app.modules.inventory.alerts import run

    return await run(session)


async def close_drawers(session: AsyncSession) -> str:
    from app.modules.registers.service import close_overnight

    return await close_overnight(session)
