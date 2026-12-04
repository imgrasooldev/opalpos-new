import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Status = Literal["ok", "warn", "down"]


class Check(BaseModel):
    key: str
    label: str
    status: Status
    detail: str
    latency_ms: float | None = None


class TrafficMinute(BaseModel):
    minute: datetime
    requests: int
    errors: int


class Traffic(BaseModel):
    started_at: datetime
    uptime_seconds: int
    requests_1h: int
    errors_1h: int
    avg_ms: float | None
    p95_ms: float | None
    minutes: list[TrafficMinute]


class JobOut(BaseModel):
    name: str
    label: str
    status: Status
    every_seconds: int
    last_run_at: datetime | None
    last_ok: bool | None
    detail: str | None
    runs: int
    failures: int


class DormantShop(BaseModel):
    id: uuid.UUID
    name: str
    last_seen_at: datetime | None
    created_at: datetime


class ShopActivity(BaseModel):
    shops_active_24h: int
    shops_active_7d: int
    users_active_24h: int
    signed_in_devices: int
    owner_sessions_30m: int
    dormant: list[DormantShop]


class Monitoring(BaseModel):
    status: Status
    checked_at: datetime
    environment: str
    version: str
    checks: list[Check]
    traffic: Traffic
    jobs: list[JobOut]
    shops: ShopActivity
    errors_24h: int
    open_error_groups: int


class ErrorGroup(BaseModel):
    fingerprint: str
    error_type: str
    message: str
    method: str
    route: str
    count: int
    shops_affected: int
    first_seen: datetime
    last_seen: datetime
    fixed: bool


class ErrorOccurrence(BaseModel):
    id: uuid.UUID
    created_at: datetime
    method: str
    path: str
    business_id: uuid.UUID | None
    business_name: str | None
    user_id: uuid.UUID | None
    admin_id: uuid.UUID | None


class ErrorDetail(BaseModel):
    group: ErrorGroup
    traceback: str
    occurrences: list[ErrorOccurrence]
