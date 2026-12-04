"""Request timing and error capture for the SaaS admin Monitoring page.

Traffic numbers are kept in memory for the last hour, per API process. Unexpected errors are saved
to the error_events table (and still logged / sent to Sentry when it is set up).
"""

import hashlib
import logging
import time
import traceback
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.modules.monitoring.models import ErrorEvent

logger = logging.getLogger("opalpos.errors")

STARTED_AT = datetime.now(UTC)
WINDOW_MINUTES = 60
MAX_SAMPLES_PER_MINUTE = 2000
SKIP_PATHS = {"/health"}
# The Monitoring page polls itself; keep that out of the traffic numbers (errors are still saved).
NOT_COUNTED_PREFIX = "/api/v1/admin/monitoring"


@dataclass
class Bucket:
    requests: int = 0
    errors: int = 0
    durations: list[float] = field(default_factory=list)


class RequestStats:
    def __init__(self) -> None:
        self.buckets: dict[int, Bucket] = {}

    def add(self, duration_ms: float, status_code: int, now: float | None = None) -> None:
        minute = int((now or time.time()) // 60)
        bucket = self.buckets.get(minute)
        if bucket is None:
            bucket = self.buckets[minute] = Bucket()
            for old in [m for m in self.buckets if m <= minute - WINDOW_MINUTES]:
                del self.buckets[old]
        bucket.requests += 1
        if status_code >= 500:
            bucket.errors += 1
        if len(bucket.durations) < MAX_SAMPLES_PER_MINUTE:
            bucket.durations.append(duration_ms)

    def last_hour(self, now: float | None = None) -> list[tuple[int, Bucket]]:
        current = int((now or time.time()) // 60)
        return [
            (m, self.buckets.get(m) or Bucket()) for m in range(current - WINDOW_MINUTES + 1, current + 1)
        ]

    def reset(self) -> None:
        self.buckets.clear()


stats = RequestStats()


def fingerprint(exc: BaseException, route: str) -> str:
    frames = traceback.extract_tb(exc.__traceback__)
    where = f"{frames[-1].filename}:{frames[-1].lineno}" if frames else ""
    return hashlib.sha1(f"{type(exc).__name__}|{route}|{where}".encode()).hexdigest()[:16]


async def record_error(request: Request, exc: BaseException) -> str | None:
    """Save the error in its own DB session; never let this raise. Returns the error id."""
    from app.core.database import SessionLocal
    from app.modules.monitoring.models import ErrorEvent

    route_obj = request.scope.get("route")
    route = getattr(route_obj, "path", None) or request.url.path
    state = request.state
    try:
        async with SessionLocal() as session:
            event = ErrorEvent(
                fingerprint=fingerprint(exc, route),
                method=request.method,
                route=route[:255],
                path=request.url.path[:500],
                error_type=type(exc).__name__[:150],
                message=(str(exc) or type(exc).__name__)[:1000],
                traceback="".join(traceback.format_exception(exc))[-8000:],
                business_id=getattr(state, "business_id", None),
                user_id=getattr(state, "user_id", None),
                admin_id=getattr(state, "admin_id", None),
            )
            session.add(event)
            await _tell_admins(session, event)
            await session.commit()
            return str(event.id)
    except Exception:  # noqa: BLE001 - monitoring must not break the response
        logger.exception("Could not save the error")
        return None


async def _tell_admins(session: AsyncSession, event: ErrorEvent) -> None:
    """Once a day per kind of error, so a broken page doesn't flood the bell."""
    from app.modules.admin.models import AdminRole
    from app.modules.notifications.service import notify_admins

    await notify_admins(
        session,
        [AdminRole.SuperAdmin, AdminRole.Support],
        kind="server_error",
        level="warning",
        title=f"Server error: {event.error_type}",
        body=f"{event.method} {event.route}: {event.message[:200]}",
        link="/admin/monitoring",
        key=f"error:{event.fingerprint}:{datetime.now(UTC):%Y%m%d}",
    )


def install_monitoring(app: FastAPI) -> None:
    @app.middleware("http")
    async def monitor(request: Request, call_next):  # type: ignore[no-untyped-def]
        if request.url.path in SKIP_PATHS:
            return await call_next(request)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            stats.add((time.perf_counter() - started) * 1000, 500)
            logger.exception("Unhandled error on %s %s", request.method, request.url.path)
            try:
                import sentry_sdk

                sentry_sdk.capture_exception(exc)
            except ImportError:
                pass
            error_id = await record_error(request, exc)
            return JSONResponse(
                status_code=500,
                content={
                    "error": {
                        "code": "server_error",
                        "message": "Something went wrong on our side. Our team has been told.",
                        "id": error_id,
                    }
                },
            )
        if not request.url.path.startswith(NOT_COUNTED_PREFIX):
            stats.add((time.perf_counter() - started) * 1000, response.status_code)
        return response
