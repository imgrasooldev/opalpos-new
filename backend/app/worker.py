"""Celery app for background and scheduled jobs (reports, notifications, clean-up)."""

import asyncio
from datetime import UTC, datetime

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery("opalpos", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "heartbeat-every-5-minutes": {"task": "app.worker.heartbeat", "schedule": 300.0},
        "admin-temp-data-every-10-minutes": {"task": "app.worker.delete_admin_temp_data", "schedule": 600.0},
    },
)


@celery_app.task
def heartbeat() -> str:
    """Placeholder scheduled job: proves worker and beat are running."""
    return datetime.now(UTC).isoformat()


@celery_app.task
def delete_admin_temp_data() -> int:
    """Delete rows a SaaS admin made while "opened as owner", once their time is up."""
    return asyncio.run(_delete_admin_temp_data())


async def _delete_admin_temp_data() -> int:
    # Imported here so every model is registered and a fresh engine is used in this event loop.
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    import app.models  # noqa: F401
    from app.core.admin_temp import delete_expired_admin_rows

    engine = create_async_engine(settings.database_url)
    try:
        async with async_sessionmaker(engine)() as session:
            return await delete_expired_admin_rows(session)
    finally:
        await engine.dispose()
