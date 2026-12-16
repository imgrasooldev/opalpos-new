"""How long OpalPOS keeps each kind of data (Admin → Privacy → Data retention).

Admins can shorten or lengthen the logs below within safe limits; the nightly jobs read these
values. Shop business data (products, customers, sales) stays while the shop is open; a closed
shop is deleted after its closing grace period, and its backups age out with the nightly ones.
"""

from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.models import PlatformAdmin
from app.modules.platform.models import PlatformSetting

KEY = "retention"
REQUEST_KEEP_DAYS = 730  # CCPA: keep records of requests for 24 months


class Retention(BaseModel):
    login_history_days: int = Field(default=180, ge=30, le=730)
    email_log_days: int = Field(default=90, ge=30, le=730)  # emails and SMS
    error_report_days: int = Field(default=30, ge=7, le=365)
    read_notification_days: int = Field(default=90, ge=14, le=730)
    survey_answer_days: int = Field(default=730, ge=90, le=1825)


async def get_retention(session: AsyncSession) -> Retention:
    row = await session.get(PlatformSetting, KEY)
    return Retention.model_validate(row.value) if row and isinstance(row.value, dict) else Retention()


async def save_retention(session: AsyncSession, admin: PlatformAdmin, data: Retention) -> Retention:
    from app.modules.admin.audit import audit

    row = await session.get(PlatformSetting, KEY)
    value = data.model_dump(mode="json")
    if row is None:
        session.add(PlatformSetting(key=KEY, value=value, updated_by=admin.name))
    else:
        row.value, row.updated_by = value, admin.name
    audit(
        session,
        admin,
        "changed_retention",
        ", ".join(f"{k.removesuffix('_days').replace('_', ' ')} {v} days" for k, v in value.items()),
    )
    await session.commit()
    return data


def cutoff(days: int) -> datetime:
    return datetime.now(UTC) - timedelta(days=days)
