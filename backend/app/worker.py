"""Celery app for background and scheduled jobs (reports, notifications, clean-up).

Every job runs through app.modules.monitoring.jobs.run_recorded, so the SaaS admin Monitoring page
can show when it last ran and whether it worked.
"""

import asyncio

from celery import Celery

from app.core.config import get_settings
from app.modules.monitoring import jobs

settings = get_settings()

celery_app = Celery("opalpos", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        name: {"task": f"app.worker.{name}", "schedule": float(every)}
        for name, (_label, every) in jobs.JOBS.items()
    },
)


@celery_app.task
def heartbeat() -> str:
    """Proves worker and beat are running."""
    return asyncio.run(jobs.run_recorded("heartbeat", jobs.heartbeat))


@celery_app.task
def delete_admin_temp_data() -> str:
    """Delete rows a SaaS admin made while "opened as owner", once their time is up."""
    return asyncio.run(jobs.run_recorded("delete_admin_temp_data", jobs.delete_admin_temp_data))


@celery_app.task
def delete_old_errors() -> str:
    return asyncio.run(jobs.run_recorded("delete_old_errors", jobs.delete_old_errors))


@celery_app.task
def expire_trials() -> str:
    """Trials whose time is up become "expired": the shop is blocked until it has a plan."""
    return asyncio.run(jobs.run_recorded("expire_trials", jobs.expire_trials))


@celery_app.task
def remind_trials_ending() -> str:
    return asyncio.run(jobs.run_recorded("remind_trials_ending", jobs.remind_trials_ending))


@celery_app.task
def delete_old_notifications() -> str:
    return asyncio.run(jobs.run_recorded("delete_old_notifications", jobs.delete_old_notifications))


@celery_app.task
def enforce_overdue() -> str:
    """Overdue bills: the shop becomes "payment due", gets reminders, then is blocked ("unpaid")."""
    return asyncio.run(jobs.run_recorded("enforce_overdue", jobs.enforce_overdue))


@celery_app.task
def delete_closed_shops() -> str:
    """Delete shops whose deletion date (set by a SaaS admin) has passed."""
    return asyncio.run(jobs.run_recorded("delete_closed_shops", jobs.delete_closed_shops))


@celery_app.task
def delete_old_logins() -> str:
    """Login history is kept 180 days."""
    return asyncio.run(jobs.run_recorded("delete_old_logins", jobs.delete_old_logins))


@celery_app.task
def check_backups() -> str:
    """Server backups late or not copied off the server: tell super admins."""
    return asyncio.run(jobs.run_recorded("check_backups", jobs.check_backups))


@celery_app.task
def check_alerts() -> str:
    """Web app, API, emails, jobs, disk and errors: open or resolve alerts."""
    return asyncio.run(jobs.run_recorded("check_alerts", jobs.check_alerts))


@celery_app.task
def privacy_tasks() -> str:
    """Delete survey answers and privacy requests past their keep time; remind about requests due soon."""
    return asyncio.run(jobs.run_recorded("privacy_tasks", jobs.privacy_tasks))


@celery_app.task
def staff_transfers() -> str:
    """Make scheduled staff transfers whose date has come."""
    return asyncio.run(jobs.run_recorded("staff_transfers", jobs.staff_transfers))


@celery_app.task
def stock_alerts() -> str:
    """Bells for items that ran out; the morning stock summary (low, out, expiring) per location."""
    return asyncio.run(jobs.run_recorded("stock_alerts", jobs.stock_alerts))


@celery_app.task
def close_drawers() -> str:
    """Cash drawers still open past the shop's closing time (midnight by default) end by themselves."""
    return asyncio.run(jobs.run_recorded("close_drawers", jobs.close_drawers))
