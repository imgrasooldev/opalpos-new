import uuid

from fastapi import APIRouter, BackgroundTasks, status

from app.core.sorting import ListPage, PageParam, PageSizeParam, SearchParam, SortParam
from app.modules.admin.deps import CurrentAdmin, SupportAdmin
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.notifications import service
from app.modules.notifications.schemas import AnnouncementCreate, AnnouncementOut, Inbox

router = APIRouter(tags=["notifications"])


@router.get("/notifications", response_model=Inbox)
async def my_notifications(user: CurrentUser, session: SessionDep) -> Inbox:
    """Latest notifications for the bell, newest first, with the unread count."""
    return await service.inbox(session, user_id=user.id)


@router.post("/notifications/read-all", status_code=status.HTTP_204_NO_CONTENT)
async def read_all(user: CurrentUser, session: SessionDep) -> None:
    await service.mark_read(session, None, user_id=user.id)


@router.post("/notifications/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def read_one(notification_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> None:
    await service.mark_read(session, notification_id, user_id=user.id)


@router.get("/admin/notifications", response_model=Inbox)
async def admin_notifications(admin: CurrentAdmin, session: SessionDep) -> Inbox:
    return await service.inbox(session, admin_id=admin.id)


@router.post("/admin/notifications/read-all", status_code=status.HTTP_204_NO_CONTENT)
async def admin_read_all(admin: CurrentAdmin, session: SessionDep) -> None:
    await service.mark_read(session, None, admin_id=admin.id)


@router.post("/admin/notifications/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def admin_read_one(notification_id: uuid.UUID, admin: CurrentAdmin, session: SessionDep) -> None:
    await service.mark_read(session, notification_id, admin_id=admin.id)


@router.get("/admin/announcements", response_model=ListPage[AnnouncementOut])
async def announcements(
    _: CurrentAdmin,
    session: SessionDep,
    q: SearchParam = None,
    sort: SortParam = None,
    page: PageParam = 1,
    page_size: PageSizeParam = 25,
) -> ListPage[AnnouncementOut]:
    rows, total = await service.list_announcements(session, q=q, sort=sort, page=page, page_size=page_size)
    return ListPage(
        items=[AnnouncementOut.model_validate(a) for a in rows], total=total, page=page, page_size=page_size
    )


@router.post("/admin/announcements", response_model=AnnouncementOut, status_code=status.HTTP_201_CREATED)
async def send_announcement(
    data: AnnouncementCreate, admin: SupportAdmin, session: SessionDep, background: BackgroundTasks
) -> AnnouncementOut:
    """Send to every active shop's owners (or everyone), in the bell and optionally by email."""
    outbox = service.Outbox()
    announcement = await service.send_announcement(session, admin, data, outbox)
    background.add_task(outbox.send)
    return AnnouncementOut.model_validate(announcement)
