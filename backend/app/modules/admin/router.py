import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.core.config import get_settings
from app.core.dashboard_layout import DashboardLayout
from app.core.errors import AppError
from app.core.mailer import send_email
from app.core.periods import FromParam, ToParam
from app.core.sorting import ListPage, PageParam, PageSizeParam, SearchParam, SortParam
from app.core.throttle import client_ip
from app.modules.admin import (
    account,
    backup,
    devices,
    health,
    onboarding,
    restore,
    search,
    security,
    server_backups,
    service,
    setup,
    team,
    trends,
)
from app.modules.admin.audit import audit
from app.modules.admin.deps import BillingAdmin, CurrentAdmin, SuperAdmin, SupportAdmin
from app.modules.admin.models import PlatformAdmin
from app.modules.admin.schemas import (
    ActionOut,
    AdminCreate,
    AdminForgotRequest,
    AdminLoginRequest,
    AdminLoginResponse,
    AdminMember,
    AdminMemberUpdate,
    AdminMfaRequest,
    AdminOut,
    AdminResetRequest,
    BusinessCreate,
    BusinessDetail,
    BusinessPage,
    BusinessRow,
    BusinessUpdate,
    CodeRequest,
    DeletionSchedule,
    OwnerSession,
    OwnerUpdate,
    PasswordChange,
    PasswordReset,
    PlatformStats,
    RecoveryCodesOut,
    SignedOut,
    StoreSetup,
    TestData,
    TotpDisable,
    TotpSetupOut,
)
from app.modules.auth import logins
from app.modules.auth.deps import SessionDep
from app.modules.auth.models import LoginEvent
from app.modules.auth.schemas import MessageOut
from app.modules.billing import admin as billing_admin
from app.modules.billing import reports
from app.modules.billing.schemas import AdminPlanOut, PlanCreate, PlanUpdate, ReportOut, SubscriptionUpdate
from app.modules.business import export
from app.modules.business.models import Business
from app.modules.notifications import shop_emails
from app.modules.notifications.service import Outbox

router = APIRouter(prefix="/admin", tags=["saas admin"])


@router.post("/auth/login", response_model=AdminLoginResponse)
async def login(
    data: AdminLoginRequest, session: SessionDep, request: Request, background: BackgroundTasks
) -> AdminLoginResponse:
    """Password step. With two-step login on, returns mfa_required and a 5-minute mfa_token.

    5 wrong passwords in a row lock the email for 15 minutes (429). Only from allowed addresses."""
    try:
        await security.check_address(session, request)
        response = await account.login(session, data.email, data.password, client_ip(request), request)
    except AppError as error:
        await logins.record(
            request,
            login=data.email,
            method="password",
            success=False,
            reason=error.code,
            admin_email=data.email,
        )
        raise
    if not response.mfa_required:
        await _signed_in_event(request, background, session, data.email, "password")
    return response


@router.post("/auth/password/forgot", response_model=MessageOut)
async def forgot_password(
    data: AdminForgotRequest, session: SessionDep, request: Request, background: BackgroundTasks
) -> MessageOut:
    """Email a 6-digit code. Always the same answer, so nobody learns which emails are admins."""
    found = await account.start_password_reset(session, data.email, client_ip(request))
    if found:
        email, code = found
        settings = get_settings()
        link = f"{settings.app_url}/admin/reset-password?{urlencode({'email': email, 'code': code})}"
        subject, body = await shop_emails.reset_code(
            session, code, link, settings.password_reset_minutes, admin=True
        )
        background.add_task(send_email, email, subject, body)
    return MessageOut(message="If this is an admin email, we sent a code to it.")


@router.post("/auth/password/reset")
async def reset_password(data: AdminResetRequest, session: SessionDep) -> None:
    """New password with the emailed code. Every browser is signed out; two-step login stays on."""
    await account.reset_password(session, data.email, data.code, data.password)


@router.post("/auth/mfa", response_model=AdminLoginResponse)
async def login_with_code(
    data: AdminMfaRequest, session: SessionDep, request: Request, background: BackgroundTasks
) -> AdminLoginResponse:
    """Code step: 6-digit code from the authenticator app, or a recovery code."""
    admin_id = account.admin_id_of_ticket(data.mfa_token)
    try:
        await security.check_address(session, request)
        response = await account.login_with_code(session, data.mfa_token, data.code, request)
    except AppError as error:
        if admin_id is not None:
            await logins.record(
                request,
                login="2-step code",
                method="code",
                success=False,
                reason=error.code,
                admin_id=admin_id,
            )
        raise
    admin = await session.get(PlatformAdmin, admin_id) if admin_id else None
    if admin is not None:
        await _signed_in_event(request, background, session, admin.email, "code")
    return response


async def _signed_in_event(
    request: Request, background: BackgroundTasks, session: SessionDep, email: str, method: str
) -> None:
    """Login history, and an email when this admin signs in from a device and address never used before."""
    admin = await session.scalar(select(PlatformAdmin).where(PlatformAdmin.email == email.strip().lower()))
    if admin is None:
        return
    event = await logins.record(request, login=admin.email, method=method, success=True, admin_id=admin.id)
    had_logins = await session.scalar(
        select(LoginEvent.id).where(
            LoginEvent.admin_id == admin.id, LoginEvent.success.is_(True), LoginEvent.id != event.id
        )
    )
    if had_logins is not None and await logins.is_new_device(session, event):
        subject, body = await security.new_device_email(session, admin, event)
        background.add_task(send_email, admin.email, subject, body)


@router.get("/auth/sessions", response_model=list[security.SessionOut])
async def my_sessions(
    admin: CurrentAdmin, session: SessionDep, request: Request
) -> list[security.SessionOut]:
    """Browsers where I'm signed in to the admin panel (this one is marked current)."""
    return await security.open_sessions(session, admin.id, getattr(request.state, "admin_session_id", None))


@router.delete("/auth/sessions/{session_id}")
async def end_my_session(session_id: uuid.UUID, admin: CurrentAdmin, session: SessionDep) -> None:
    await security.end_session(session, admin, session_id)


@router.post("/auth/logout")
async def logout(admin: CurrentAdmin, session: SessionDep, request: Request) -> None:
    """Ends this browser's session, so its token stops working even if it was copied."""
    current = getattr(request.state, "admin_session_id", None)
    if current is not None:
        await security.end_session(session, admin, current, quiet=True)


@router.post("/auth/renew", response_model=AdminLoginResponse)
async def renew(admin: CurrentAdmin, session: SessionDep, request: Request) -> AdminLoginResponse:
    """A newer token while the admin is working, up to 12 hours after the log-in."""
    return await account.renew(session, admin, getattr(request.state, "admin_session_id", None))


@router.post("/auth/sessions/sign-out-others", response_model=MessageOut)
async def end_my_other_sessions(admin: CurrentAdmin, session: SessionDep, request: Request) -> MessageOut:
    count = await security.end_other_sessions(
        session, admin, getattr(request.state, "admin_session_id", None)
    )
    return MessageOut(message=f"Signed out {count} other browser{'s' if count != 1 else ''}.")


@router.get("/auth/logins", response_model=list[logins.LoginOut])
async def my_logins(admin: CurrentAdmin, session: SessionDep) -> list[logins.LoginOut]:
    """My last 50 tries to log in to the admin panel."""
    return await security.admin_logins(session, admin.id)


@router.get("/security/sessions", response_model=list[security.SessionOut])
async def all_sessions(_: SuperAdmin, session: SessionDep, request: Request) -> list[security.SessionOut]:
    """Every admin's signed-in browsers."""
    return await security.open_sessions(session, None, getattr(request.state, "admin_session_id", None))


@router.delete("/security/sessions/{session_id}")
async def end_any_session(session_id: uuid.UUID, admin: SuperAdmin, session: SessionDep) -> None:
    await security.end_session(session, admin, session_id, any_admin=True)


@router.get("/security/logins", response_model=list[logins.LoginOut])
async def all_admin_logins(
    _: SuperAdmin, session: SessionDep, admin_id: uuid.UUID | None = None
) -> list[logins.LoginOut]:
    """The last 50 admin logins (good and failed), for one admin or all."""
    return await security.admin_logins(session, admin_id)


@router.get("/security/allowed-ips", response_model=security.AllowedIps)
async def allowed_ips(_: SuperAdmin, session: SessionDep, request: Request) -> security.AllowedIps:
    return await security.get_allowed(session, request)


@router.put("/security/allowed-ips", response_model=security.AllowedIps)
async def set_allowed_ips(
    data: security.AllowedIps, admin: SuperAdmin, session: SessionDep, request: Request
) -> security.AllowedIps:
    """Empty list: any address. Otherwise the admin panel works only from these addresses or ranges."""
    return await security.set_allowed(session, admin, request, data)


@router.get("/devices", response_model=devices.DevicesPage)
async def device_list(
    _: CurrentAdmin,
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=1000)] = 25,
    show: devices.Show = "all",
    q: Annotated[str, Query(max_length=100)] = "",
    current: Annotated[str, Query(max_length=40)] = "",
) -> devices.DevicesPage:
    """Every shop's registers: online, last seen, browser and the app build it has loaded."""
    return await devices.devices_page(
        session, page=page, page_size=page_size, show=show, q=q, current=current
    )


@router.post("/devices/{register_id}/unlock")
async def unlock_register(register_id: uuid.UUID, admin: SupportAdmin, session: SessionDep) -> None:
    """Reset the wait after too many wrong PINs on this register."""
    await devices.unlock_register(session, admin, register_id)


@router.post("/devices/unlock-address")
async def unlock_address(data: devices.AddressIn, admin: SupportAdmin, session: SessionDep) -> None:
    """Reset the wait after too many wrong activation codes from this internet address."""
    await devices.unlock_address(session, admin, data.address)


@router.get("/onboarding", response_model=onboarding.OnboardingPage)
async def onboarding_list(
    _: CurrentAdmin,
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=1000)] = 20,
    show: onboarding.Filter = "all",
    q: Annotated[str, Query(max_length=100)] = "",
) -> onboarding.OnboardingPage:
    """How far each shop got with setting up, the funnel, and shops stuck after 3 days."""
    return await onboarding.onboarding_page(session, page=page, page_size=page_size, show=show, q=q)


@router.get("/businesses/{business_id}/onboarding", response_model=onboarding.ShopOnboarding)
async def business_onboarding(
    business_id: uuid.UUID, _: CurrentAdmin, session: SessionDep
) -> onboarding.ShopOnboarding:
    return await onboarding.shop_onboarding(session, business_id)


@router.post("/businesses/{business_id}/onboarding/remind", response_model=onboarding.ShopOnboarding)
async def business_onboarding_remind(
    business_id: uuid.UUID, admin: SupportAdmin, session: SessionDep, background: BackgroundTasks
) -> onboarding.ShopOnboarding:
    """Email the owner the steps left (at most once a day)."""
    mails, shop = await onboarding.send_reminder(session, admin, business_id)
    for to, subject, body in mails:
        background.add_task(send_email, to, subject, body)
    return shop.model_copy(update={"last_nudged_at": datetime.now(UTC)})


@router.get("/search", response_model=search.SearchOut)
async def search_everything(
    admin: CurrentAdmin, session: SessionDep, q: Annotated[str, Query(max_length=100)] = ""
) -> search.SearchOut:
    """Shops, people, invoices (billing admins) and tickets, five of each."""
    return await search.search(session, admin, q)


@router.get("/shop-health", response_model=health.HealthPage)
async def shop_health(
    _: CurrentAdmin,
    session: SessionDep,
    level: Literal["high", "medium", "healthy"] | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: PageSizeParam = 50,
    sort: SortParam = None,
) -> health.HealthPage:
    """Trialing and paying shops by health score (0-100), worst first, with the reasons."""
    return await health.health_page(session, level=level, q=q, page=page, page_size=page_size, sort=sort)


@router.get("/auth/me", response_model=AdminOut)
async def me(admin: CurrentAdmin) -> AdminOut:
    out = AdminOut.model_validate(admin)
    out.recovery_codes_left = account.recovery_codes_left(admin)
    return out


@router.post("/auth/password", response_model=AdminLoginResponse)
async def change_password(
    data: PasswordChange, admin: CurrentAdmin, session: SessionDep, request: Request
) -> AdminLoginResponse:
    """Other sessions are signed out; this one gets a new token."""
    return await account.change_password(session, admin, data.current_password, data.new_password, request)


@router.post("/auth/2fa/setup", response_model=TotpSetupOut)
async def start_two_step(admin: CurrentAdmin, session: SessionDep) -> TotpSetupOut:
    return await account.start_totp(session, admin)


@router.post("/auth/2fa/enable", response_model=RecoveryCodesOut)
async def enable_two_step(data: CodeRequest, admin: CurrentAdmin, session: SessionDep) -> RecoveryCodesOut:
    """Turn on after a good code. The recovery codes are shown only this once."""
    return RecoveryCodesOut(codes=await account.enable_totp(session, admin, data.code))


@router.post("/auth/2fa/disable")
async def disable_two_step(data: TotpDisable, admin: CurrentAdmin, session: SessionDep) -> None:
    await account.disable_totp(session, admin, data.password, data.code)


@router.post("/auth/2fa/recovery-codes", response_model=RecoveryCodesOut)
async def new_recovery_codes(data: CodeRequest, admin: CurrentAdmin, session: SessionDep) -> RecoveryCodesOut:
    return RecoveryCodesOut(codes=await account.regenerate_recovery_codes(session, admin, data.code))


@router.get("/admins", response_model=ListPage[AdminMember])
async def list_admins(
    _: SuperAdmin,
    session: SessionDep,
    q: SearchParam = None,
    sort: SortParam = None,
    page: PageParam = 1,
    page_size: PageSizeParam = 25,
) -> ListPage[AdminMember]:
    rows, total = await team.list_admins(session, q=q, sort=sort, page=page, page_size=page_size)
    return ListPage(
        items=[AdminMember.model_validate(a) for a in rows], total=total, page=page, page_size=page_size
    )


@router.post("/admins", response_model=AdminMember, status_code=status.HTTP_201_CREATED)
async def add_admin(data: AdminCreate, me: SuperAdmin, session: SessionDep) -> AdminMember:
    return AdminMember.model_validate(await team.add_admin(session, me, data))


@router.patch("/admins/{admin_id}", response_model=AdminMember)
async def update_admin(
    admin_id: uuid.UUID, data: AdminMemberUpdate, me: SuperAdmin, session: SessionDep
) -> AdminMember:
    """Change name, email, role or password, or turn off. Keeps at least one active super admin."""
    return AdminMember.model_validate(await team.update_admin(session, me, admin_id, data))


@router.post("/admins/{admin_id}/reset-2fa", response_model=AdminMember)
async def reset_admin_two_step(admin_id: uuid.UUID, me: SuperAdmin, session: SessionDep) -> AdminMember:
    """For an admin who lost their phone and recovery codes."""
    return AdminMember.model_validate(await team.reset_admin_2fa(session, me, admin_id))


@router.get("/stats", response_model=PlatformStats)
async def stats(_: CurrentAdmin, session: SessionDep) -> PlatformStats:
    return await service.stats(session)


@router.get("/dashboard-layout", response_model=DashboardLayout)
async def dashboard_layout(admin: CurrentAdmin) -> DashboardLayout:
    return DashboardLayout.model_validate({"widgets": admin.dashboard_layout})


@router.put("/dashboard-layout", response_model=DashboardLayout)
async def save_dashboard_layout(
    data: DashboardLayout, admin: CurrentAdmin, session: SessionDep
) -> DashboardLayout:
    """Your own card order, sizes and hidden cards. Send widgets: null to go back to the default."""
    admin.dashboard_layout = None if data.widgets is None else [w.model_dump() for w in data.widgets]
    await session.commit()
    return data


@router.get("/trends", response_model=trends.PlatformTrends)
async def platform_trends(
    _: CurrentAdmin, session: SessionDep, start: FromParam = None, end: ToParam = None
) -> trends.PlatformTrends:
    """Dashboard charts: sign-ups, shops in use, money collected and support load from one day to another."""
    return await trends.platform_trends(session, start, end)


@router.get("/businesses", response_model=BusinessPage)
async def businesses(
    _: CurrentAdmin,
    session: SessionDep,
    search: Annotated[str | None, Query(max_length=100)] = None,
    status: Literal["active", "suspended", "pending"] | None = None,
    plan_status: Literal["trialing", "active", "past_due", "expired", "canceled", "unpaid"] | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=1000)] = 20,
    sort: SortParam = None,
    joined_from: FromParam = None,
    joined_to: ToParam = None,
) -> BusinessPage:
    """`from` / `to` (YYYY-MM-DD, UTC) keep shops that signed up in those days."""
    return await service.list_businesses(
        session,
        search,
        status,
        page,
        page_size,
        plan_status,
        sort,
        joined_from=joined_from,
        joined_to=joined_to,
    )


@router.post("/businesses", response_model=BusinessRow, status_code=status.HTTP_201_CREATED)
async def create_business(
    data: BusinessCreate, admin: SupportAdmin, session: SessionDep, background: BackgroundTasks
) -> BusinessRow:
    """Add a shop with its owner (on the free trial, like a sign-up). Without a first password the
    owner is emailed a link to set one; with it, a welcome email (username, how to log in)."""
    outbox = Outbox()
    row = await service.create_business(session, admin, data, outbox)
    background.add_task(outbox.send)
    return row


@router.get("/businesses/{business_id}/setup", response_model=setup.ShopSetup)
async def shop_setup(business_id: uuid.UUID, _: CurrentAdmin, session: SessionDep) -> setup.ShopSetup:
    """The shop's locations and registers, and how far each location is: setup, shipped, paired, live."""
    return await setup.shop_setup(session, business_id)


@router.post(
    "/businesses/{business_id}/setup/stores",
    response_model=setup.ShopSetup,
    status_code=status.HTTP_201_CREATED,
)
async def add_store(
    business_id: uuid.UUID, data: StoreSetup, admin: SupportAdmin, session: SessionDep
) -> setup.ShopSetup:
    """A new location with its registers. It stays (unlike what is added while opened as owner)."""
    return await setup.add_store(session, admin, business_id, data)


@router.post(
    "/businesses/{business_id}/setup/stores/{branch_id}/registers",
    response_model=setup.ShopSetup,
    status_code=status.HTTP_201_CREATED,
)
async def add_registers(
    business_id: uuid.UUID,
    branch_id: uuid.UUID,
    data: setup.AddRegisters,
    admin: SupportAdmin,
    session: SessionDep,
) -> setup.ShopSetup:
    return await setup.add_registers(session, admin, business_id, branch_id, data.count)


@router.delete("/businesses/{business_id}/setup/registers/{register_id}", response_model=setup.ShopSetup)
async def remove_register(
    business_id: uuid.UUID, register_id: uuid.UUID, admin: SupportAdmin, session: SessionDep
) -> setup.ShopSetup:
    """Delete a register that was never used; one with sales or drawer history is only turned off."""
    return await setup.remove_register(session, admin, business_id, register_id)


@router.post("/businesses/{business_id}/setup/registers/{register_id}/code", response_model=setup.CodeSheet)
async def register_code(
    business_id: uuid.UUID, register_id: uuid.UUID, admin: SupportAdmin, session: SessionDep
) -> setup.CodeSheet:
    """A new 24-hour activation code for one register, also when it has a device (app removed, device swapped)."""
    return await setup.register_code(session, admin, business_id, register_id)


@router.put("/businesses/{business_id}/setup/stores/{branch_id}/shipped", response_model=setup.ShopSetup)
async def store_shipped(
    business_id: uuid.UUID,
    branch_id: uuid.UUID,
    data: setup.Shipped,
    admin: SupportAdmin,
    session: SessionDep,
) -> setup.ShopSetup:
    return await setup.set_shipped(session, admin, business_id, branch_id, data.shipped)


@router.post("/businesses/{business_id}/setup/codes", response_model=setup.CodeSheet)
async def pairing_codes(
    business_id: uuid.UUID, data: setup.CodesFor, admin: SupportAdmin, session: SessionDep
) -> setup.CodeSheet:
    """New 7-day activation codes for every register without a device, to print. Older codes stop working."""
    return await setup.pairing_codes(session, admin, business_id, data.branch_id)


@router.get("/businesses/{business_id}", response_model=BusinessDetail)
async def business_detail(business_id: uuid.UUID, _: CurrentAdmin, session: SessionDep) -> BusinessDetail:
    return await service.business_detail(session, business_id)


@router.patch("/businesses/{business_id}", response_model=BusinessRow)
async def update_business(
    business_id: uuid.UUID,
    data: BusinessUpdate,
    admin: SupportAdmin,
    session: SessionDep,
    background: BackgroundTasks,
) -> BusinessRow:
    """Edit details, or suspend (is_active=false) / re-activate. Suspended users cannot log in.
    The owner is emailed when the shop is paused or turned back on."""
    outbox = Outbox()
    row = await service.update_business(session, admin, business_id, data, outbox)
    background.add_task(outbox.send)
    return row


@router.post("/businesses/{business_id}/approve", response_model=BusinessRow)
async def approve_business(
    business_id: uuid.UUID, admin: SuperAdmin, session: SessionDep, background: BackgroundTasks
) -> BusinessRow:
    """Super admins only. Opens a pending shop, starts its free trial and emails its owner."""
    outbox = Outbox()
    row = await service.approve_business(session, admin, business_id, outbox)
    background.add_task(outbox.send)
    return row


@router.get("/businesses/{business_id}/export")
async def export_business(business_id: uuid.UUID, admin: SupportAdmin, session: SessionDep) -> Response:
    """Everything about the shop as a ZIP of CSV files (with internal ticket notes)."""
    data = await export.export_zip(session, business_id, include_internal=True)
    business = await session.get(Business, business_id)
    assert business is not None
    audit(session, admin, "exported_data", None, business)
    await session.commit()
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{export.file_name(business)}"'},
    )


async def _backup_response(
    session: SessionDep, admin: CurrentAdmin, business: Business | None
) -> StreamingResponse:
    out = backup.spool()
    try:
        counts = await backup.write_backup(
            session, out, business_id=business.id if business else None, made_by=admin.email
        )
    except Exception:
        out.close()
        raise
    size = out.tell()
    audit(
        session,
        admin,
        "downloaded_backup",
        f"{'Shop' if business else 'Full'} backup: {sum(counts.values()):,} rows in {len(counts)} tables",
        business,
    )
    await session.commit()
    return StreamingResponse(
        backup.chunks(out),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{backup.file_name(business)}"',
            "Content-Length": str(size),
        },
    )


@router.get("/businesses/{business_id}/logins", response_model=logins.LoginPage)
async def business_logins(
    business_id: uuid.UUID,
    _: SupportAdmin,
    session: SessionDep,
    page: PageParam = 1,
    page_size: PageSizeParam = 20,
    result: Literal["ok", "failed"] | None = None,
) -> logins.LoginPage:
    """Every try to log in to this shop (password and PIN), newest first. Kept 180 days."""
    return await logins.shop_logins(session, business_id, page=page, page_size=page_size, result=result)


@router.get("/backups/server", response_model=server_backups.ServerBackups)
async def server_backup_status(_: SuperAdmin) -> server_backups.ServerBackups:
    """The nightly server backups: the last one, the files kept, and the off-site copy."""
    return server_backups.read_status()


async def _backup_body(request: Request) -> bytes:
    size = int(request.headers.get("content-length") or 0)
    if size > restore.MAX_BYTES:
        raise AppError(413, "too_big", "The file is over 200 MB.")
    data = await request.body()
    if not data:
        raise AppError(422, "no_file", "Choose a backup ZIP file.")
    return data


@router.post("/backups/restore/check", response_model=restore.RestoreCheck)
async def restore_check(_: SuperAdmin, session: SessionDep, request: Request) -> restore.RestoreCheck:
    """Body: a one-shop backup ZIP. Says what is in it and whether it can be restored. Changes nothing."""
    return await restore.check(session, await _backup_body(request))


@router.post("/backups/restore", response_model=restore.RestoreResult)
async def restore_shop(
    admin: SuperAdmin,
    session: SessionDep,
    request: Request,
    confirm: Annotated[str, Query(max_length=60)] = "",
) -> restore.RestoreResult:
    """Body: a one-shop backup ZIP; confirm = the shop's web address. Brings back a deleted shop."""
    return await restore.restore(session, admin, await _backup_body(request), confirm)


@router.get("/backups/all")
async def backup_all(admin: SuperAdmin, session: SessionDep) -> StreamingResponse:
    """Every shop and the platform's own tables, as one ZIP (no passwords, PINs or tokens)."""
    return await _backup_response(session, admin, None)


@router.get("/businesses/{business_id}/backup")
async def backup_business(
    business_id: uuid.UUID, admin: SuperAdmin, session: SessionDep
) -> StreamingResponse:
    """All of one shop's data, every table, as one ZIP (no passwords, PINs or tokens)."""
    business = await session.get(Business, business_id)
    if business is None:
        raise AppError(404, "not_found", "Business not found.")
    return await _backup_response(session, admin, business)


@router.post("/businesses/{business_id}/deletion", response_model=BusinessDetail)
async def schedule_deletion(
    business_id: uuid.UUID, data: DeletionSchedule, admin: SuperAdmin, session: SessionDep
) -> BusinessDetail:
    """Closing shop: everything is deleted after `days` (default 30). The owner is emailed."""
    return await service.schedule_deletion(session, admin, business_id, data.days)


@router.delete("/businesses/{business_id}/deletion", response_model=BusinessDetail)
async def cancel_deletion(business_id: uuid.UUID, admin: SuperAdmin, session: SessionDep) -> BusinessDetail:
    return await service.cancel_deletion(session, admin, business_id)


@router.delete("/businesses/{business_id}")
async def delete_business(business_id: uuid.UUID, admin: SuperAdmin, session: SessionDep) -> None:
    await service.delete_business(session, admin, business_id)


@router.patch("/businesses/{business_id}/owner", response_model=BusinessDetail)
async def update_owner(
    business_id: uuid.UUID, data: OwnerUpdate, admin: SupportAdmin, session: SessionDep
) -> BusinessDetail:
    return await service.update_owner(session, admin, business_id, data)


@router.post("/businesses/{business_id}/owner/password")
async def reset_owner_password(
    business_id: uuid.UUID, data: PasswordReset, admin: SupportAdmin, session: SessionDep
) -> None:
    """Set a new owner password; the owner is signed out everywhere."""
    await service.reset_owner_password(session, admin, business_id, data.password)


@router.post("/businesses/{business_id}/owner/two-step/reset")
async def reset_owner_two_step(business_id: uuid.UUID, admin: SupportAdmin, session: SessionDep) -> None:
    """Turn off the owner's two-step login (lost phone and recovery codes). After checking who they are."""
    await service.reset_owner_two_step(session, admin, business_id)


@router.post("/businesses/{business_id}/sign-out", response_model=SignedOut)
async def sign_out_everyone(business_id: uuid.UUID, admin: SupportAdmin, session: SessionDep) -> SignedOut:
    return SignedOut(sessions=await service.sign_out_everyone(session, admin, business_id))


@router.post("/businesses/{business_id}/open-as-owner", response_model=OwnerSession)
async def open_as_owner(
    business_id: uuid.UUID, admin: SupportAdmin, session: SessionDep, setup_mode: bool = False
) -> OwnerSession:
    """Short shop session as the owner. Rows created in it are deleted after admin_temp_data_hours,
    unless setup_mode: then they stay (products, stock, taxes, staff...) and sales are off."""
    return await service.open_as_owner(session, admin, business_id, setup_mode)


@router.get("/businesses/{business_id}/test-data", response_model=TestData)
async def test_data(business_id: uuid.UUID, _: CurrentAdmin, session: SessionDep) -> TestData:
    """Rows admins added while open as the owner that are not deleted yet."""
    return TestData(
        rows=await service.admin_test_rows(session, business_id), hours=get_settings().admin_temp_data_hours
    )


@router.delete("/businesses/{business_id}/test-data", response_model=TestData)
async def delete_test_data(business_id: uuid.UUID, admin: SupportAdmin, session: SessionDep) -> TestData:
    """Delete those rows now. Comes back with how many were deleted."""
    rows = await service.delete_admin_test_data(session, admin, business_id)
    return TestData(rows=rows, hours=get_settings().admin_temp_data_hours)


@router.get("/businesses/{business_id}/activity", response_model=list[ActionOut])
async def business_activity(
    business_id: uuid.UUID,
    _: CurrentAdmin,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    before: datetime | None = None,
) -> list[ActionOut]:
    """Newest first, `limit` at a time; `before` = the created_at of the last one shown."""
    return await service.business_activity(session, business_id, limit=limit, before=before)


@router.get("/plans", response_model=list[AdminPlanOut])
async def plans(_: CurrentAdmin, session: SessionDep) -> list[AdminPlanOut]:
    """Every plan, with how many shops are on it."""
    return await billing_admin.list_plans(session)


@router.post("/plans", response_model=AdminPlanOut, status_code=status.HTTP_201_CREATED)
async def create_plan(data: PlanCreate, admin: BillingAdmin, session: SessionDep) -> AdminPlanOut:
    return await billing_admin.create_plan(session, admin, data)


@router.patch("/plans/{plan_id}", response_model=AdminPlanOut)
async def update_plan(
    plan_id: uuid.UUID, data: PlanUpdate, admin: BillingAdmin, session: SessionDep
) -> AdminPlanOut:
    """Edit price or limits, hide from shops, or stop new sign-ups on it (is_active=false)."""
    return await billing_admin.update_plan(session, admin, plan_id, data)


@router.patch("/businesses/{business_id}/subscription", response_model=BusinessRow)
async def update_subscription(
    business_id: uuid.UUID, data: SubscriptionUpdate, admin: BillingAdmin, session: SessionDep
) -> BusinessRow:
    """Change plan, extend the trial, or set the status (e.g. active after a manual payment)."""
    business = await billing_admin.update_subscription(session, admin, business_id, data)
    return (await service.rows(session, [business]))[0]


@router.get("/reports", response_model=ReportOut)
async def report(
    _: BillingAdmin,
    session: SessionDep,
    months: Annotated[int, Query(ge=2, le=36)] = 12,
    start: FromParam = None,
    end: ToParam = None,
) -> ReportOut:
    """MRR, churn and trial conversion by calendar month (UTC), plus MRR by plan.

    The last `months` months, or with `from` (and `to`) every month that range touches."""
    return await reports.build_report(session, months, start=start, end=end)


@router.get("/reports/export")
async def export_report(
    _: BillingAdmin,
    session: SessionDep,
    kind: Literal["months", "shops"] = "months",
    months: Annotated[int, Query(ge=2, le=36)] = 12,
    start: FromParam = None,
    end: ToParam = None,
) -> Response:
    """CSV download: the monthly report, or every shop with its plan, status and MRR."""
    if kind == "months":
        body = reports.months_csv(await reports.build_report(session, months, start=start, end=end))
    else:
        body = await reports.shops_csv(session)
    name = f"opalpos-{kind}-{datetime.now(UTC):%Y-%m-%d}.csv"
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
