"""One place every admin action is written to (admin_actions): business changes and platform changes."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.models import AdminAction, PlatformAdmin
from app.modules.business.models import Business


def audit(
    session: AsyncSession,
    admin: PlatformAdmin,
    action: str,
    detail: str | None = None,
    business: Business | None = None,
) -> None:
    """Add one audit row to the session. The caller commits."""
    session.add(
        AdminAction(
            admin_id=admin.id,
            admin_name=admin.name,
            business_id=business.id if business else None,
            business_name=business.name if business else None,
            action=action,
            detail=detail[:500] if detail else None,
        )
    )
