"""What's new (release notes shown in the shop app) and the NPS survey, like Shopify / Square.

What's new: admins write short notes (new / improved / fixed) and publish them; shop users see a
dot on the header button until they open the list.

NPS: "How likely are you to recommend OpalPOS to another shop owner?" 0-10 with an optional
comment, asked of owners and managers in the app once the shop is FIRST_AFTER_DAYS old, then
again every EVERY_DAYS. "Not now" asks again after SNOOZE_DAYS. Score = % promoters (9-10)
minus % detractors (0-6).
"""

import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.admin.models import PlatformAdmin
from app.modules.auth.models import Role, User
from app.modules.business.models import Business
from app.modules.feedback.models import ChangelogEntry, ChangelogSeen, NpsResponse
from app.modules.platform.models import PlatformSetting

Tag = Literal["new", "improved", "fixed"]
SAFE_LINK = re.compile(r"^(https://|/(?![/\\]))")
SHOP_ITEMS = 30


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


# ---------- What's new ----------


class EntryIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    body: str = Field(min_length=2, max_length=5000)
    tag: Tag = "new"
    link: str | None = Field(default=None, max_length=300)
    published: bool = False

    @field_validator("link")
    @classmethod
    def safe_link(cls, value: str | None) -> str | None:
        value = (value or "").strip() or None
        if value and not SAFE_LINK.match(value):
            raise ValueError("Use an app page like /items, or a full https:// address.")
        return value


class EntryOut(BaseModel):
    id: uuid.UUID
    title: str
    body: str
    tag: Tag
    link: str | None
    published_at: datetime | None
    created_at: datetime
    created_by: str


class WhatsNew(BaseModel):
    items: list[EntryOut]
    unread: int


def _out(e: ChangelogEntry) -> EntryOut:
    return EntryOut(
        id=e.id,
        title=e.title,
        body=e.body,
        tag=e.tag,
        link=e.link,
        published_at=_utc(e.published_at) if e.published_at else None,
        created_at=_utc(e.created_at),
        created_by=e.created_by,
    )


async def whats_new(session: AsyncSession, user: User) -> WhatsNew:
    now = datetime.now(UTC)
    published = ChangelogEntry.published_at.is_not(None) & (ChangelogEntry.published_at <= now)
    rows = await session.scalars(
        select(ChangelogEntry).where(published).order_by(ChangelogEntry.published_at.desc()).limit(SHOP_ITEMS)
    )
    seen = await session.get(ChangelogSeen, user.id)
    # A new user starts "caught up" on notes from before they joined.
    since = _utc(seen.seen_at) if seen else _utc(user.created_at)
    unread = await session.scalar(
        select(func.count()).select_from(ChangelogEntry).where(published, ChangelogEntry.published_at > since)
    )
    return WhatsNew(items=[_out(e) for e in rows], unread=int(unread or 0))


async def mark_seen(session: AsyncSession, user: User) -> None:
    seen = await session.get(ChangelogSeen, user.id)
    if seen is None:
        session.add(ChangelogSeen(user_id=user.id, seen_at=datetime.now(UTC)))
    else:
        seen.seen_at = datetime.now(UTC)
    await session.commit()


async def admin_entries(session: AsyncSession) -> list[EntryOut]:
    rows = await session.scalars(
        select(ChangelogEntry).order_by(
            ChangelogEntry.published_at.is_(None).desc(),
            ChangelogEntry.published_at.desc(),
            ChangelogEntry.created_at.desc(),
        )
    )
    return [_out(e) for e in rows]


async def _entry(session: AsyncSession, entry_id: uuid.UUID) -> ChangelogEntry:
    entry = await session.get(ChangelogEntry, entry_id)
    if entry is None:
        raise AppError(404, "not_found", "Note not found.")
    return entry


def _apply(entry: ChangelogEntry, data: EntryIn) -> None:
    entry.title, entry.body, entry.tag, entry.link = (
        data.title.strip(),
        data.body.strip(),
        data.tag,
        data.link,
    )
    if data.published and entry.published_at is None:
        entry.published_at = datetime.now(UTC)
    elif not data.published:
        entry.published_at = None


async def create_entry(session: AsyncSession, admin: PlatformAdmin, data: EntryIn) -> EntryOut:
    from app.modules.admin.audit import audit

    entry = ChangelogEntry(title="", body="", tag="new", created_by=admin.name)
    _apply(entry, data)
    session.add(entry)
    audit(session, admin, "published_note" if data.published else "drafted_note", entry.title)
    await session.commit()
    return _out(entry)


async def update_entry(
    session: AsyncSession, admin: PlatformAdmin, entry_id: uuid.UUID, data: EntryIn
) -> EntryOut:
    from app.modules.admin.audit import audit

    entry = await _entry(session, entry_id)
    was_live = entry.published_at is not None
    _apply(entry, data)
    action = "published_note" if data.published and not was_live else "edited_note"
    audit(session, admin, action, entry.title)
    await session.commit()
    return _out(entry)


async def delete_entry(session: AsyncSession, admin: PlatformAdmin, entry_id: uuid.UUID) -> None:
    from app.modules.admin.audit import audit

    entry = await _entry(session, entry_id)
    audit(session, admin, "deleted_note", entry.title)
    await session.delete(entry)
    await session.commit()


# ---------- NPS ----------

NPS_KEY = "nps"


class NpsSettings(BaseModel):
    enabled: bool = True
    first_after_days: int = Field(default=30, ge=0, le=365)
    every_days: int = Field(default=90, ge=14, le=730)
    snooze_days: int = Field(default=14, ge=1, le=180)


async def nps_settings(session: AsyncSession) -> NpsSettings:
    row = await session.get(PlatformSetting, NPS_KEY)
    return NpsSettings.model_validate(row.value) if row and isinstance(row.value, dict) else NpsSettings()


async def save_nps_settings(session: AsyncSession, admin: PlatformAdmin, data: NpsSettings) -> NpsSettings:
    from app.modules.admin.audit import audit

    row = await session.get(PlatformSetting, NPS_KEY)
    value = data.model_dump(mode="json")
    if row is None:
        session.add(PlatformSetting(key=NPS_KEY, value=value, updated_by=admin.name))
    else:
        row.value, row.updated_by = value, admin.name
    audit(session, admin, "changed_nps", "on" if data.enabled else "off")
    await session.commit()
    return data


class NpsAsk(BaseModel):
    ask: bool


class NpsIn(BaseModel):
    score: int | None = Field(default=None, ge=0, le=10)  # empty = "Not now"
    comment: str | None = Field(default=None, max_length=1000)


async def should_ask(session: AsyncSession, user: User, admin_view: bool = False) -> bool:
    settings = await nps_settings(session)
    if not settings.enabled or admin_view or user.role not in (Role.Owner, Role.Manager):
        return False
    business = await session.get(Business, user.business_id)
    now = datetime.now(UTC)
    if business is None or _utc(business.created_at) > now - timedelta(days=settings.first_after_days):
        return False
    last = await session.scalar(
        select(NpsResponse)
        .where(NpsResponse.user_id == user.id)
        .order_by(NpsResponse.created_at.desc())
        .limit(1)
    )
    if last is None:
        return True
    wait = settings.every_days if last.score is not None else settings.snooze_days
    return _utc(last.created_at) <= now - timedelta(days=wait)


async def answer(session: AsyncSession, user: User, data: NpsIn, admin_view: bool = False) -> None:
    if admin_view:
        raise AppError(403, "admin_view", "Survey answers can't be given while viewing as the owner.")
    comment = (data.comment or "").strip() or None
    session.add(
        NpsResponse(
            business_id=user.business_id,
            user_id=user.id,
            score=data.score,
            comment=comment if data.score is not None else None,
        )
    )
    if data.score is not None and data.score <= 6:
        from app.modules.admin.models import AdminRole
        from app.modules.notifications.service import notify_admins

        business = await session.get(Business, user.business_id)
        await notify_admins(
            session,
            (AdminRole.SuperAdmin, AdminRole.Support),
            kind="feedback",
            title=f"Low survey score ({data.score}/10): {business.name if business else 'a shop'}",
            body=comment or "No comment.",
            link="/admin/feedback",
            level="warning",
        )
    await session.commit()


def nps_of(scores: list[int]) -> int | None:
    if not scores:
        return None
    promoters = sum(s >= 9 for s in scores)
    detractors = sum(s <= 6 for s in scores)
    return round((promoters - detractors) * 100 / len(scores))


class NpsRow(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID
    shop: str
    person: str | None
    score: int
    comment: str | None
    created_at: datetime


class NpsMonth(BaseModel):
    month: str  # 2026-12
    nps: int | None
    responses: int


class NpsPage(BaseModel):
    settings: NpsSettings
    days: int
    nps: int | None
    responses: int
    promoters: int
    passives: int
    detractors: int
    dismissed: int
    months: list[NpsMonth]
    items: list[NpsRow]
    total: int
    page: int
    page_size: int


Group = Literal["all", "promoters", "passives", "detractors", "comments"]


async def nps_page(
    session: AsyncSession, *, days: int = 90, group: Group = "all", page: int = 1, page_size: int = 25
) -> NpsPage:
    now = datetime.now(UTC)
    since = now - timedelta(days=days)
    scores = [
        s
        for s in await session.scalars(
            select(NpsResponse.score).where(NpsResponse.created_at >= since, NpsResponse.score.is_not(None))
        )
        if s is not None
    ]
    dismissed = await session.scalar(
        select(func.count())
        .select_from(NpsResponse)
        .where(NpsResponse.created_at >= since, NpsResponse.score.is_(None))
    )
    # The last 6 months, oldest first.
    start = (now.replace(day=1) - timedelta(days=150)).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )
    by_month: dict[str, list[int]] = {}
    for score, at in (
        await session.execute(
            select(NpsResponse.score, NpsResponse.created_at).where(
                NpsResponse.created_at >= start, NpsResponse.score.is_not(None)
            )
        )
    ).all():
        if score is not None:
            by_month.setdefault(f"{_utc(at):%Y-%m}", []).append(score)
    months = []
    cursor = start
    while cursor <= now:
        key = f"{cursor:%Y-%m}"
        months.append(
            NpsMonth(month=key, nps=nps_of(by_month.get(key, [])), responses=len(by_month.get(key, [])))
        )
        cursor = (cursor + timedelta(days=32)).replace(day=1)

    query = (
        select(NpsResponse, Business.name, User.name)
        .join(Business, Business.id == NpsResponse.business_id)
        .outerjoin(User, User.id == NpsResponse.user_id)
        .where(NpsResponse.created_at >= since, NpsResponse.score.is_not(None))
    )
    if group == "promoters":
        query = query.where(NpsResponse.score >= 9)
    elif group == "passives":
        query = query.where(NpsResponse.score.between(7, 8))
    elif group == "detractors":
        query = query.where(NpsResponse.score <= 6)
    elif group == "comments":
        query = query.where(NpsResponse.comment.is_not(None))
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = (
        await session.execute(
            query.order_by(NpsResponse.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    return NpsPage(
        settings=await nps_settings(session),
        days=days,
        nps=nps_of(scores),
        responses=len(scores),
        promoters=sum(s >= 9 for s in scores),
        passives=sum(7 <= s <= 8 for s in scores),
        detractors=sum(s <= 6 for s in scores),
        dismissed=int(dismissed or 0),
        months=months,
        items=[
            NpsRow(
                id=r.id,
                business_id=r.business_id,
                shop=shop,
                person=person,
                score=r.score or 0,
                comment=r.comment,
                created_at=_utc(r.created_at),
            )
            for r, shop, person in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )
