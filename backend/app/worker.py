"""Celery app for background and scheduled jobs (reports, notifications, clean-up)."""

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
    },
)


@celery_app.task
def heartbeat() -> str:
    """Placeholder scheduled job: proves worker and beat are running."""
    return datetime.now(UTC).isoformat()
