"""Import every model here so Alembic and create_all see the full schema."""

from app.core.database import Base
from app.modules.admin.models import AdminAction, PlatformAdmin
from app.modules.auth.models import PasswordResetCode, RefreshToken, Role, User
from app.modules.billing.models import Plan
from app.modules.business.models import Branch, Business
from app.modules.monitoring.models import ErrorEvent, ErrorFix, JobRun

__all__ = [
    "AdminAction",
    "Base",
    "Branch",
    "Business",
    "ErrorEvent",
    "ErrorFix",
    "JobRun",
    "PasswordResetCode",
    "Plan",
    "PlatformAdmin",
    "RefreshToken",
    "Role",
    "User",
]
