"""Create, list and mark notifications. Emails go out after the database commit."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.mailer import send_email
from app.core.sorting import apply_sort, page_of, search_filter
from app.modules.admin.audit import audit
from app.modules.admin.models import AdminRole, PlatformAdmin
from app.modules.auth.models import Role, User
from app.modules.business.models import Business
from app.modules.notifications.models import Announcement, Notification
from app.modules.notifications.schemas import AnnouncementCreate, Inbox, NotificationOut

INBOX_SIZE = 30
KEEP_READ_DAYS = 90


def _page(link: str | None) -> str:
    """Full address of an app page, shown as a button in the email."""
    return get_settings().app_url + (link if link and link.startswith("/") else "/dashboard")


async def _email(session: AsyncSession, title: str, text: str, link: str | None) -> tuple[str, str]:
    """A notification as an email (the "notification" template): the message and a button to the page."""
    from app.modules.notifications.templates import render

    return await render(session, "notification", {"title": title, "message": text, "link": _page(link)})


@dataclass
class Outbox:
    """Emails to send once the rows are committed (so nobody gets an email for a rolled-back change)."""

    emails: list[tuple[str, str, str]] = field(default_factory=list)

    async def send(self) -> None:
        for to, subject, body in self.emails:
            await send_email(to, subject, body)
        self.emails.clear()


async def _already_sent(
    session: AsyncSession, key: str, user_id: uuid.UUID | None, admin_id: uuid.UUID | None
) -> bool:
    query = select(Notification.id).where(Notification.key == key)
    query = (
        query.where(Notification.user_id == user_id)
        if user_id
        else query.where(Notification.admin_id == admin_id)
    )
    return await session.scalar(query.limit(1)) is not None


async def notify_users(
    session: AsyncSession,
    users: Iterable[User],
    *,
    kind: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    level: str = "info",
    key: str | None = None,
    email: bool = False,
    outbox: Outbox | None = None,
) -> int:
    count = 0
    for user in users:
        if key and await _already_sent(session, key, user.id, None):
            continue
        session.add(
            Notification(user_id=user.id, kind=kind, level=level, title=title, body=body, link=link, key=key)
        )
        count += 1
        if email and user.email and outbox is not None:
            outbox.emails.append((user.email, *await _email(session, title, body or title, link)))
    return count


async def owners_of(session: AsyncSession, business_id: uuid.UUID) -> list[User]:
    return list(
        await session.scalars(
            select(User).where(User.business_id == business_id, User.role == Role.Owner, User.is_active)
        )
    )


async def notify_owners(session: AsyncSession, business_id: uuid.UUID, **kwargs: object) -> int:
    return await notify_users(session, await owners_of(session, business_id), **kwargs)  # type: ignore[arg-type]


async def notify_admins(
    session: AsyncSession,
    roles: Iterable[AdminRole],
    *,
    kind: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    level: str = "info",
    key: str | None = None,
    email: bool = False,
    outbox: Outbox | None = None,
) -> int:
    admins = await session.scalars(
        select(PlatformAdmin).where(PlatformAdmin.is_active, PlatformAdmin.role.in_([r.value for r in roles]))
    )
    count = 0
    for admin in admins:
        if key and await _already_sent(session, key, None, admin.id):
            continue
        session.add(
            Notification(
                admin_id=admin.id, kind=kind, level=level, title=title, body=body, link=link, key=key
            )
        )
        count += 1
        if email and outbox is not None:
            outbox.emails.append(
                (admin.email, *await _email(session, title, body or title, link or "/admin"))
            )
    return count


async def notify_admin_ids(
    session: AsyncSession,
    admin_ids: Iterable[uuid.UUID],
    *,
    kind: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    level: str = "info",
) -> int:
    count = 0
    for admin_id in admin_ids:
        session.add(
            Notification(admin_id=admin_id, kind=kind, level=level, title=title, body=body, link=link)
        )
        count += 1
    return count


# ----- inbox -----


async def inbox(
    session: AsyncSession, *, user_id: uuid.UUID | None = None, admin_id: uuid.UUID | None = None
) -> Inbox:
    owner = Notification.user_id == user_id if user_id else Notification.admin_id == admin_id
    rows = await session.scalars(
        select(Notification).where(owner).order_by(Notification.created_at.desc()).limit(INBOX_SIZE)
    )
    unread = await session.scalar(
        select(func.count(Notification.id)).where(owner, Notification.read_at.is_(None))
    )
    return Inbox(items=[NotificationOut.model_validate(n) for n in rows], unread=unread or 0)


async def mark_read(
    session: AsyncSession,
    notification_id: uuid.UUID | None,
    *,
    user_id: uuid.UUID | None = None,
    admin_id: uuid.UUID | None = None,
) -> None:
    """One notification, or all of them when notification_id is None."""
    owner = Notification.user_id == user_id if user_id else Notification.admin_id == admin_id
    query = update(Notification).where(owner, Notification.read_at.is_(None))
    if notification_id is not None:
        exists = await session.scalar(
            select(Notification.id).where(owner, Notification.id == notification_id)
        )
        if exists is None:
            raise AppError(404, "not_found", "Notification not found.")
        query = query.where(Notification.id == notification_id)
    await session.execute(query.values(read_at=datetime.now(UTC)))
    await session.commit()


async def delete_old(session: AsyncSession) -> int:
    from app.modules.privacy.retention import get_retention

    days = (await get_retention(session)).read_notification_days
    cutoff = datetime.now(UTC) - timedelta(days=days)
    result = await session.execute(
        delete(Notification).where(Notification.read_at.is_not(None), Notification.created_at < cutoff)
    )
    await session.commit()
    return result.rowcount or 0  # type: ignore[attr-defined]


# ----- announcements -----


async def send_announcement(
    session: AsyncSession, admin: PlatformAdmin, data: AnnouncementCreate, outbox: Outbox
) -> Announcement:
    query = (
        select(User).join(Business, Business.id == User.business_id).where(User.is_active, Business.is_active)
    )
    if data.audience == "owners":
        query = query.where(User.role == Role.Owner)
    users = list(await session.scalars(query))
    announcement = Announcement(
        title=data.title,
        body=data.body,
        level=data.level,
        audience=data.audience,
        link=data.link,
        emailed=data.email,
        admin_id=admin.id,
        admin_name=admin.name,
    )
    session.add(announcement)
    audit(session, admin, "sent_announcement", f"{data.title} (to {data.audience})")
    announcement.recipients = await notify_users(
        session,
        users,
        kind="announcement",
        title=data.title,
        body=data.body,
        link=data.link,
        level=data.level,
        email=data.email,
        outbox=outbox,
    )
    await session.commit()
    return announcement


async def list_announcements(
    session: AsyncSession,
    *,
    q: str | None = None,
    sort: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[Announcement], int]:
    query = select(Announcement)
    if (
        match := search_filter(q, Announcement.title, Announcement.body, Announcement.admin_name)
    ) is not None:
        query = query.where(match)
    query = apply_sort(
        query,
        sort,
        {
            "sent": Announcement.created_at,
            "title": func.lower(Announcement.title),
            "level": Announcement.level,
            "audience": Announcement.audience,
            "recipients": Announcement.recipients,
            "by": func.lower(Announcement.admin_name),
        },
        "-sent",
        Announcement.id,
    )
    return await page_of(session, query, page, page_size)
