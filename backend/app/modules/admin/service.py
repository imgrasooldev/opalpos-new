"""Platform admin: login, platform numbers, and managing businesses."""

import secrets
import uuid
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.admin_temp import count_admin_rows, delete_admin_rows
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.periods import day_bounds
from app.core.security import create_access_token, hash_password
from app.core.sorting import apply_sort
from app.modules.admin import setup
from app.modules.admin.audit import audit
from app.modules.admin.models import AdminAction, PlatformAdmin
from app.modules.admin.schemas import (
    ActionOut,
    BranchOut,
    BusinessCreate,
    BusinessDetail,
    BusinessPage,
    BusinessRow,
    BusinessUpdate,
    BusinessUser,
    DayCount,
    OwnerSession,
    OwnerUpdate,
    PlatformStats,
)
from app.modules.auth.models import RefreshToken, Role, User
from app.modules.auth.service import create_business_with_owner, create_invite
from app.modules.billing import history
from app.modules.billing.models import Plan, SubscriptionStatus
from app.modules.billing.service import as_utc, chosen_plan, live_status, shown_status
from app.modules.business import stores
from app.modules.business.models import Branch, Business
from app.modules.notifications import shop_emails
from app.modules.notifications.service import Outbox, notify_owners, owners_of
from app.modules.platform.service import get_platform_settings


async def create_admin(
    session: AsyncSession, name: str, email: str, password: str, role: str = "super_admin"
) -> PlatformAdmin:
    email = email.strip().lower()
    if await session.scalar(select(PlatformAdmin.id).where(PlatformAdmin.email == email)):
        raise AppError(409, "admin_exists", "An admin with this email already exists.")
    admin = PlatformAdmin(name=name, email=email, role=role, password_hash=hash_password(password))
    session.add(admin)
    await session.commit()
    return admin


async def stats(session: AsyncSession) -> PlatformStats:
    now = datetime.now(UTC)
    total = await session.scalar(select(func.count(Business.id))) or 0
    active = await session.scalar(select(func.count(Business.id)).where(Business.is_active)) or 0
    pending = await session.scalar(
        select(func.count(Business.id)).where(Business.is_active, Business.approved_at.is_(None))
    )
    users = await session.scalar(select(func.count(User.id))) or 0
    new_7d = await session.scalar(
        select(func.count(Business.id)).where(Business.created_at >= now - timedelta(days=7))
    )
    new_30d = await session.scalar(
        select(func.count(Business.id)).where(Business.created_at >= now - timedelta(days=30))
    )

    start = (now - timedelta(days=13)).date()
    recent = await session.scalars(
        select(Business.created_at).where(Business.created_at >= datetime.combine(start, datetime.min.time()))
    )
    per_day = Counter(created.date() for created in recent)
    days = [start + timedelta(days=offset) for offset in range(14)]

    # Counted as of now, over shops that are not paused: an ended trial is "expired" even before
    # the hourly job flips it, and a paused shop is not on trial.
    status_now = live_status(now)
    counts = dict(
        (
            await session.execute(
                select(status_now, func.count(Business.id)).where(Business.is_active).group_by(status_now)
            )
        ).all()
    )
    status_counts = {status.value: int(counts.get(status.value, 0)) for status in SubscriptionStatus}
    trialing = status_counts[SubscriptionStatus.Trialing.value]
    expired = status_counts[SubscriptionStatus.Expired.value]
    ending = await session.scalar(
        select(func.count(Business.id)).where(
            Business.is_active,
            Business.subscription_status == SubscriptionStatus.Trialing,
            Business.trial_ends_at > now,
            Business.trial_ends_at <= now + timedelta(days=3),
        )
    )
    mrr = await session.scalar(
        select(func.coalesce(func.sum(Plan.price_monthly_cents), 0))
        .select_from(Business)
        .join(Plan, Plan.id == Business.plan_id)
        .where(Business.is_active, Business.subscription_status.in_(["active", "past_due"]))
    )

    return PlatformStats(
        status_counts=status_counts,
        businesses_trialing=trialing or 0,
        trials_ending_3d=ending or 0,
        businesses_expired=expired or 0,
        mrr_cents=mrr or 0,
        businesses_total=total,
        businesses_active=active - (pending or 0),
        businesses_suspended=total - active,
        businesses_pending=pending or 0,
        users_total=users,
        new_businesses_7d=new_7d or 0,
        new_businesses_30d=new_30d or 0,
        signups_last_14_days=[DayCount(day=day, count=per_day.get(day, 0)) for day in days],
    )


async def list_businesses(
    session: AsyncSession,
    search: str | None,
    status: str | None,
    page: int,
    page_size: int,
    plan_status: str | None = None,
    sort: str | None = None,
    *,
    joined_from: date | None = None,
    joined_to: date | None = None,
) -> BusinessPage:
    query = select(Business)
    low, high = day_bounds(joined_from, joined_to)
    if low:
        query = query.where(Business.created_at >= low)
    if high:
        query = query.where(Business.created_at < high)
    if search:
        term = f"%{search.strip().lower()}%"
        owners = select(User.business_id).where(
            or_(func.lower(User.username).like(term), func.lower(User.name).like(term))
        )
        query = query.where(
            or_(
                func.lower(Business.name).like(term),
                Business.slug.like(term),
                func.lower(Business.email).like(term),
                Business.phone.like(term),
                Business.id.in_(owners),
            )
        )
    if status == "active":
        query = query.where(Business.is_active, Business.approved_at.is_not(None))
    elif status == "pending":
        query = query.where(Business.is_active, Business.approved_at.is_(None))
    elif status == "suspended":
        query = query.where(Business.is_active.is_(False))
    if plan_status:
        query = query.where(live_status(datetime.now(UTC)) == plan_status)

    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    businesses = (
        await session.scalars(
            apply_sort(
                query,
                sort,
                {
                    "name": func.lower(Business.name),
                    "created": Business.created_at,
                    "status": Business.is_active,
                    "plan": Business.subscription_status,
                },
                "-created",
                Business.id,
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return BusinessPage(
        items=await rows(session, list(businesses)), total=total, page=page, page_size=page_size
    )


async def business_detail(session: AsyncSession, business_id: uuid.UUID) -> BusinessDetail:
    business = await _get_business(session, business_id)
    row = (await rows(session, [business]))[0]
    users = (
        await session.scalars(select(User).where(User.business_id == business.id).order_by(User.created_at))
    ).all()
    branches = (
        await session.scalars(
            select(Branch).where(Branch.business_id == business.id).order_by(Branch.created_at)
        )
    ).all()
    owner = next((u for u in users if u.role == Role.Owner), None)
    return BusinessDetail(
        **row.model_dump(),
        currency=business.currency,
        timezone=business.timezone,
        owner=BusinessUser.model_validate(owner) if owner else None,
        users=[BusinessUser.model_validate(u) for u in users],
        branches=[BranchOut.model_validate(b) for b in branches],
    )


async def create_business(
    session: AsyncSession, admin: PlatformAdmin, data: BusinessCreate, outbox: Outbox | None = None
) -> BusinessRow:
    """The owner is emailed: a set-your-password link, or (with a first password) a welcome."""
    _check_timezone(data.timezone)
    if not data.password and not data.email:
        raise AppError(
            422,
            "email_or_password",
            "Add the owner's email (we send a link to set the password) or set a first password.",
        )
    business, owner = await create_business_with_owner(
        session,
        business_name=data.business_name.strip(),
        owner_name=data.owner_name.strip(),
        username=data.username,
        email=data.email,
        phone=data.phone,
        # No password yet: a random one nobody knows, until the owner sets theirs with the link.
        password=data.password or secrets.token_urlsafe(32),
        plan=await chosen_plan(session, data.plan_id, public_only=False) if data.plan_id else None,
    )
    business.timezone = data.timezone
    if data.slug:
        business.slug = await stores.check_new_slug(session, data.slug, business)
    await session.flush()
    await setup.first_stores(session, business, data.stores)
    _log(session, admin, business, "created_business", None if data.password else "invite emailed")
    if owner.email and outbox is not None:
        if data.password:
            outbox.emails.append((owner.email, *await shop_emails.welcome(session, owner, business)))
        else:
            token = await create_invite(session, owner)
            outbox.emails.append((owner.email, *await shop_emails.invite(session, owner, business, token)))
    await session.commit()
    return (await rows(session, [business]))[0]


async def update_business(
    session: AsyncSession,
    admin: PlatformAdmin,
    business_id: uuid.UUID,
    data: BusinessUpdate,
    outbox: Outbox | None = None,
) -> BusinessRow:
    business = await _get_business(session, business_id)
    changes = data.model_dump(exclude_unset=True)
    if "timezone" in changes:
        _check_timezone(changes["timezone"])
    if "email" in changes and changes["email"]:
        changes["email"] = changes["email"].lower()
    if "is_active" in changes and changes["is_active"] is None:
        del changes["is_active"]
    for key in ("name", "slug"):
        if key in changes and changes[key] is None:
            del changes[key]
    if "slug" in changes:
        changes["slug"] = await stores.check_new_slug(session, changes["slug"], business)

    before = await history.snapshot(session, business)
    if "is_active" in changes and changes["is_active"] != business.is_active:
        _log(session, admin, business, "activated" if changes["is_active"] else "suspended")
        if outbox is not None:
            subject, body = await (shop_emails.resumed if changes["is_active"] else shop_emails.paused)(
                session, business
            )
            for owner in await owners_of(session, business.id):
                if owner.email:
                    outbox.emails.append((owner.email, subject, body))
    edited = [key for key in changes if key != "is_active" and getattr(business, key) != changes[key]]
    if edited:
        _log(session, admin, business, "edited_business", ", ".join(edited))
    for key, value in changes.items():
        setattr(business, key, value)
    await history.record(session, business, before)
    await session.commit()
    return (await rows(session, [business]))[0]


async def approve_business(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID, outbox: Outbox
) -> BusinessRow:
    """Let a pending shop in. Its free trial starts now and its owner is emailed."""
    business = await _get_business(session, business_id)
    if business.approved_at is None:
        before = await history.snapshot(session, business)
        business.approved_at = datetime.now(UTC)
        if business.subscription_status == SubscriptionStatus.Trialing and business.trial_ends_at is None:
            platform = await get_platform_settings(session)
            business.trial_ends_at = business.approved_at + timedelta(days=platform.trial_days)
        _log(session, admin, business, "approved")
        for owner in await owners_of(session, business.id):
            if owner.email:
                outbox.emails.append((owner.email, *await shop_emails.approved(session, owner, business)))
        await history.record(session, business, before)
        await session.commit()
    return (await rows(session, [business]))[0]


async def update_owner(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID, data: OwnerUpdate
) -> BusinessDetail:
    business = await _get_business(session, business_id)
    owner = await _get_owner(session, business.id)
    changes = {
        k: v
        for k, v in data.model_dump(exclude_unset=True).items()
        if not (k in {"name", "username"} and v is None)
    }
    if changes.get("email"):
        changes["email"] = changes["email"].lower()
    for field in ("username", "email", "phone"):
        value = changes.get(field)
        if value and value != getattr(owner, field):
            taken = await session.scalar(
                select(User.id).where(getattr(User, field) == value, User.id != owner.id)
            )
            if taken:
                raise AppError(409, f"{field}_taken", f"Another account already uses this {field}.")
    edited = [key for key in changes if getattr(owner, key) != changes[key]]
    if edited:
        _log(session, admin, business, "edited_owner", ", ".join(edited))
    for key, value in changes.items():
        setattr(owner, key, value)
    await session.commit()
    return await business_detail(session, business.id)


async def reset_owner_password(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID, password: str
) -> None:
    """Set a new owner password and sign the owner out of every device."""
    business = await _get_business(session, business_id)
    owner = await _get_owner(session, business.id)
    owner.password_hash = hash_password(password)
    await _revoke_tokens(session, [owner.id])
    _log(session, admin, business, "reset_password", f"Owner @{owner.username}")
    await session.commit()


async def reset_owner_two_step(session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID) -> None:
    """The owner lost their phone and recovery codes: two-step login off, signed out everywhere."""
    from app.modules.auth import two_step

    business = await _get_business(session, business_id)
    owner = await _get_owner(session, business.id)
    await two_step.reset(session, owner)
    _log(session, admin, business, "reset_two_step", f"Owner @{owner.username}")
    await session.commit()


async def sign_out_everyone(session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID) -> int:
    """Revoke every refresh token in the business and end every open session."""
    business = await _get_business(session, business_id)
    user_ids = list(await session.scalars(select(User.id).where(User.business_id == business.id)))
    count = await _revoke_tokens(session, user_ids)
    # Open sessions end now too, not when their access token runs out.
    await session.execute(
        update(User).where(User.id.in_(user_ids)).values(token_version=User.token_version + 1)
    )
    _log(session, admin, business, "signed_out_everyone", f"{count} session(s)")
    await session.commit()
    return count


async def open_as_owner(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID, setup_mode: bool = False
) -> OwnerSession:
    business = await _get_business(session, business_id)
    if not business.is_active:
        raise AppError(409, "business_suspended", "Activate this business before opening it.")
    owner = await _get_owner(session, business.id)
    settings = get_settings()
    minutes = settings.setup_session_minutes if setup_mode else settings.impersonation_minutes
    kept = "new data stays" if setup_mode else f"new data kept {settings.admin_temp_data_hours} h"
    _log(
        session,
        admin,
        business,
        "opened_for_setup" if setup_mode else "opened_as_owner",
        f"{minutes} min session; {kept}",
    )
    await session.commit()
    return OwnerSession(
        access_token=create_access_token(
            owner.id,
            business.id,
            owner.role.value,
            impersonator_id=admin.id,
            minutes=minutes,
            version=owner.token_version,
            admin_version=admin.token_version,
            setup=setup_mode,
        ),
        expires_in=minutes * 60,
        temp_data_hours=settings.admin_temp_data_hours,
    )


async def admin_test_rows(session: AsyncSession, business_id: uuid.UUID) -> int:
    business = await _get_business(session, business_id)
    return await count_admin_rows(session, business.id)


async def delete_admin_test_data(session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID) -> int:
    """Delete now what admins added while open as the owner, instead of waiting for its time."""
    business = await _get_business(session, business_id)
    deleted = await delete_admin_rows(session, business.id)
    _log(session, admin, business, "deleted_test_data", f"{deleted} row(s)")
    await session.commit()
    return deleted


async def delete_business(session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID) -> None:
    """Delete a business and all its data now. The activity log keeps its name."""
    business = await _get_business(session, business_id)
    await purge_business(session, business, admin_id=admin.id, actor=admin.name)
    await session.commit()


async def purge_business(
    session: AsyncSession,
    business: Business,
    *,
    admin_id: uuid.UUID | None,
    actor: str,
    detail: str | None = None,
) -> None:
    """Delete the shop with its users, branches, tokens, tickets and notifications.

    Kept, without the link to the shop: OpalPOS invoices and payments (the books need them),
    plan history and the audit log, which keep the shop's name. The caller commits.
    """
    from app.modules.auth.models import PasswordResetCode
    from app.modules.notifications.models import Notification
    from app.modules.platform.models import FeatureFlagShop
    from app.modules.support.models import Ticket, TicketMessage

    history.record_deleted(session, business, await history.snapshot(session, business))
    user_ids = list(await session.scalars(select(User.id).where(User.business_id == business.id)))
    ticket_ids = select(Ticket.id).where(Ticket.business_id == business.id)
    await session.execute(delete(TicketMessage).where(TicketMessage.ticket_id.in_(ticket_ids)))
    await session.execute(delete(Ticket).where(Ticket.business_id == business.id))
    if user_ids:
        await session.execute(delete(RefreshToken).where(RefreshToken.user_id.in_(user_ids)))
        await session.execute(delete(PasswordResetCode).where(PasswordResetCode.user_id.in_(user_ids)))
        await session.execute(delete(Notification).where(Notification.user_id.in_(user_ids)))
    await session.execute(delete(FeatureFlagShop).where(FeatureFlagShop.business_id == business.id))
    await session.execute(delete(User).where(User.business_id == business.id))
    await session.execute(delete(Branch).where(Branch.business_id == business.id))
    await session.execute(
        update(AdminAction).where(AdminAction.business_id == business.id).values(business_id=None)
    )
    session.add(
        AdminAction(
            admin_id=admin_id,
            admin_name=actor,
            business_id=None,
            business_name=business.name,
            action="deleted_business",
            detail=detail,
        )
    )
    await session.delete(business)


async def schedule_deletion(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID, days: int
) -> BusinessDetail:
    """Closing shop: delete everything after `days`. The owner is emailed and can download the data."""

    business = await _get_business(session, business_id)
    business.delete_after = datetime.now(UTC) + timedelta(days=days)
    when = f"{business.delete_after:%B %d, %Y}"
    audit(session, admin, "scheduled_deletion", f"Data deleted on {when}", business)
    outbox = Outbox()
    await notify_owners(
        session,
        business.id,
        kind="shop_deletion",
        level="warning",
        title=f"Your OpalPOS shop will be deleted on {when}",
        body="All its data will be removed for good. Download a copy before then: "
        "Settings > Plan & billing > Download your data. Contact support if this is a mistake.",
        link="/settings/plan",
        email=True,
        outbox=outbox,
    )
    await session.commit()
    await outbox.send()
    return await business_detail(session, business.id)


async def cancel_deletion(
    session: AsyncSession, admin: PlatformAdmin, business_id: uuid.UUID
) -> BusinessDetail:
    business = await _get_business(session, business_id)
    if business.delete_after is not None:
        business.delete_after = None
        audit(session, admin, "canceled_deletion", None, business)
        outbox = Outbox()
        await notify_owners(
            session,
            business.id,
            kind="shop_deletion",
            title="Your OpalPOS shop will not be deleted",
            body="The deletion was canceled. Your shop and its data stay as they are.",
            link="/settings/plan",
            email=True,
            outbox=outbox,
        )
        await session.commit()
        await outbox.send()
    return await business_detail(session, business.id)


async def delete_due_shops(session: AsyncSession) -> int:
    """Daily job: delete shops whose deletion date has passed."""
    due = list(
        await session.scalars(
            select(Business).where(
                Business.delete_after.is_not(None), Business.delete_after < datetime.now(UTC)
            )
        )
    )
    for business in due:
        await purge_business(session, business, admin_id=None, actor="OpalPOS", detail="Scheduled deletion")
    await session.commit()
    return len(due)


async def business_activity(
    session: AsyncSession, business_id: uuid.UUID, limit: int = 30, before: datetime | None = None
) -> list[ActionOut]:
    """Newest first; pass the last one's time as `before` for the next page ("Show more")."""
    await _get_business(session, business_id)
    query = select(AdminAction).where(AdminAction.business_id == business_id)
    if before is not None:
        query = query.where(AdminAction.created_at < before)
    actions = await session.scalars(
        query.order_by(AdminAction.created_at.desc(), AdminAction.id.desc()).limit(limit)
    )
    return [ActionOut.model_validate(a) for a in actions]


async def _get_business(session: AsyncSession, business_id: uuid.UUID) -> Business:
    business = await session.get(Business, business_id)
    if business is None:
        raise AppError(404, "not_found", "Business not found.")
    return business


async def _get_owner(session: AsyncSession, business_id: uuid.UUID) -> User:
    owner = await session.scalar(
        select(User).where(User.business_id == business_id, User.role == Role.Owner).order_by(User.created_at)
    )
    if owner is None:
        raise AppError(404, "no_owner", "This business has no owner account.")
    return owner


async def _revoke_tokens(session: AsyncSession, user_ids: list[uuid.UUID]) -> int:
    if not user_ids:
        return 0
    result = await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id.in_(user_ids), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    return result.rowcount or 0  # type: ignore[attr-defined]


def _log(
    session: AsyncSession, admin: PlatformAdmin, business: Business, action: str, detail: str | None = None
) -> None:
    audit(session, admin, action, detail, business)


def _check_timezone(name: str) -> None:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise AppError(422, "invalid_timezone", "Unknown time zone.") from exc


async def rows(session: AsyncSession, businesses: list[Business]) -> list[BusinessRow]:
    ids = [b.id for b in businesses]
    if not ids:
        return []
    users = {
        business_id: count
        for business_id, count in await session.execute(
            select(User.business_id, func.count(User.id))
            .where(User.business_id.in_(ids))
            .group_by(User.business_id)
        )
    }
    branches = {
        business_id: count
        for business_id, count in await session.execute(
            select(Branch.business_id, func.count(Branch.id))
            .where(Branch.business_id.in_(ids))
            .group_by(Branch.business_id)
        )
    }
    owners = {
        owner.business_id: owner
        for owner in await session.scalars(
            select(User).where(User.business_id.in_(ids), User.role == Role.Owner)
        )
    }
    plan_ids = {b.plan_id for b in businesses if b.plan_id}
    plans = (
        {p.id: p for p in await session.scalars(select(Plan).where(Plan.id.in_(plan_ids)))}
        if plan_ids
        else {}
    )
    return [
        BusinessRow(
            id=b.id,
            name=b.name,
            slug=b.slug,
            store_url=stores.store_url(b.slug),
            email=b.email,
            phone=b.phone,
            owner_name=owners[b.id].name if b.id in owners else None,
            owner_username=owners[b.id].username if b.id in owners else None,
            users_count=users.get(b.id, 0),
            branches_count=branches.get(b.id, 0),
            is_active=b.is_active,
            approved_at=as_utc(b.approved_at),
            created_at=b.created_at,
            plan_id=b.plan_id,
            plan_name=plans[b.plan_id].name if b.plan_id in plans else None,
            subscription_status=shown_status(b, plans.get(b.plan_id) if b.plan_id else None),
            trial_ends_at=as_utc(b.trial_ends_at),
            delete_after=as_utc(b.delete_after),
        )
        for b in businesses
    ]
