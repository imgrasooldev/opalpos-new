import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Request, status

from app.core.periods import SafeDate
from app.core.sorting import PageParam, PageSizeParam
from app.core.throttle import client_ip
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.logins import user_agent_of
from app.modules.auth.models import User
from app.modules.registers import code_locks, service
from app.modules.registers.schemas import (
    Activated,
    ActivateIn,
    ClockIn,
    ClockResult,
    CodeLock,
    CountResult,
    DeviceInfo,
    DrawerCount,
    DrawerEnd,
    DrawerMove,
    DrawerOpen,
    DrawerOut,
    DrawerPage,
    DrawerStart,
    Here,
    Paired,
    PairIn,
    PrinterIn,
    RegisterIn,
    RegisterOut,
    RegisterUpdate,
    TimeEntryPage,
    TimeEntryUpdate,
)
from app.modules.team.permissions import allowed, needs_password_login

router = APIRouter(tags=["registers"])

View = Annotated[User, allowed("registers.view")]
Edit = Annotated[User, allowed("registers.edit")]
Timecards = Annotated[User, allowed("timecards.view")]
FixTimecards = Annotated[User, allowed("timecards.edit")]
# The paired device's secret (the web app keeps it in an httpOnly cookie and adds this header).
DeviceToken = Annotated[str | None, Header(alias="X-Register-Token")]


# ---------- registers (back office) ----------


@router.get("/registers", response_model=list[RegisterOut])
async def list_registers(user: View, session: SessionDep) -> list[RegisterOut]:
    return await service.list_registers(session, user)


@router.get("/registers/code-lock", response_model=CodeLock)
async def code_lock(_: View, session: SessionDep, request: Request) -> CodeLock:
    """10 wrong codes in an hour lock the internet address they came from, for every device on it."""
    return CodeLock(locked_until=await code_locks.locked_until(session, client_ip(request)))


@router.delete("/registers/code-lock")
async def free_code_lock(_: Edit, session: SessionDep, request: Request) -> None:
    """Only for the address this is asked from, 3 times an hour. Needs a password log-in."""
    needs_password_login(session)
    await code_locks.free_own(session, client_ip(request))


@router.post("/registers", response_model=RegisterOut, status_code=status.HTTP_201_CREATED)
async def create_register(data: RegisterIn, user: Edit, session: SessionDep) -> RegisterOut:
    """Comes back with a one-time activation code (valid 24 hours) to type on the device."""
    return await service.create_register(session, user, data)


@router.post("/registers/pair", response_model=Paired)
async def pair(data: PairIn, user: CurrentUser, session: SessionDep, request: Request) -> Paired:
    """Make this device a register with the code from Settings → Registers."""
    return await service.pair(session, user, data, user_agent_of(request))


@router.post("/registers/activate", response_model=Activated)
async def activate(data: ActivateIn, session: SessionDep, request: Request) -> Activated:
    """Make this device a register with its activation code alone, no log-in: staff then use their PIN
    (POST /auth/device-pin). 10 wrong codes an hour from one address lock it."""
    return await service.activate(session, data, client_ip(request), user_agent_of(request))


@router.get("/registers/device", response_model=DeviceInfo)
async def device(session: SessionDep, token: DeviceToken = None) -> DeviceInfo:
    """Which register this device is, for its PIN screen (409 when it isn't one)."""
    return await service.device_info(session, token)


@router.patch("/registers/{register_id}", response_model=RegisterOut)
async def update_register(
    register_id: uuid.UUID, data: RegisterUpdate, user: Edit, session: SessionDep
) -> RegisterOut:
    return await service.update_register(session, user, register_id, data)


@router.post("/registers/{register_id}/code", response_model=RegisterOut)
async def new_code(register_id: uuid.UUID, user: Edit, session: SessionDep) -> RegisterOut:
    return await service.new_code(session, user, register_id)


@router.post("/registers/{register_id}/unpair", response_model=RegisterOut)
async def unpair(register_id: uuid.UUID, user: Edit, session: SessionDep) -> RegisterOut:
    return await service.unpair(session, user, register_id)


@router.post("/registers/{register_id}/unlock-pins", response_model=RegisterOut)
async def unlock_pins(register_id: uuid.UUID, user: View, session: SessionDep) -> RegisterOut:
    """After too many wrong PINs. Needs the approve permission and a password log-in."""
    return await service.unlock_pins(session, user, register_id)


@router.delete("/registers/{register_id}")
async def delete_register(register_id: uuid.UUID, user: Edit, session: SessionDep) -> None:
    await service.delete_register(session, user, register_id)


# ---------- on the paired device ----------


@router.get("/register", response_model=Here)
async def here(
    user: CurrentUser,
    session: SessionDep,
    token: DeviceToken = None,
    app_version: Annotated[str | None, Header(alias="X-App-Version")] = None,
    user_agent: Annotated[str | None, Header(alias="User-Agent")] = None,
) -> Here:
    return await service.here(session, user, token, app_version, user_agent)


@router.post("/register/drawer/start", response_model=Here)
async def start_drawer(
    data: DrawerStart, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> Here:
    return await service.start_drawer(session, user, token, data)


@router.post("/register/drawer/move", response_model=Here)
async def move_cash(
    data: DrawerMove, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> Here:
    """Pay in / pay out: cash put in or taken out of the drawer, with a reason."""
    return await service.move_cash(session, user, token, data)


@router.post("/register/drawer/open", response_model=Here)
async def open_by_hand(
    data: DrawerOpen, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> Here:
    """Record that the drawer was opened without a sale. The register's browser opens it."""
    return await service.open_by_hand(session, user, token, data)


@router.put("/register/printer", response_model=Here)
async def set_printer(data: PrinterIn, user: Edit, session: SessionDep, token: DeviceToken = None) -> Here:
    return await service.set_printer(session, user, token, data)


@router.post("/register/drawer/count", response_model=CountResult)
async def count_drawer(
    data: DrawerCount, user: CurrentUser, session: SessionDep, token: DeviceToken
) -> CountResult:
    """Count the drawer during the day (e.g. a cashier handing over). With blind count on,
    people without registers.view get no expected cash or difference back."""
    return await service.count_drawer(session, user, token, data)


@router.post("/register/drawer/end", response_model=DrawerOut)
async def end_drawer(
    data: DrawerEnd, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> DrawerOut:
    return await service.end_drawer(session, user, token, data)


@router.post("/register/clock", response_model=ClockResult)
async def clock(
    data: ClockIn, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> ClockResult:
    return await service.clock(session, user, token, data.action, data.job_id)


# ---------- reports ----------


@router.get("/drawers", response_model=DrawerPage)
async def list_drawers(
    user: View,
    session: SessionDep,
    branch_id: uuid.UUID | None = None,
    register_id: uuid.UUID | None = None,
    status: Literal["open", "closed", "uncounted"] | None = None,
    date_from: SafeDate = None,
    date_to: SafeDate = None,
    page: PageParam = 1,
    page_size: PageSizeParam = 50,
) -> DrawerPage:
    return await service.list_drawers(
        session,
        user,
        branch_id=branch_id,
        register_id=register_id,
        status=status,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@router.get("/drawers/{drawer_id}", response_model=DrawerOut)
async def drawer_detail(drawer_id: uuid.UUID, user: View, session: SessionDep) -> DrawerOut:
    return await service.drawer_detail(session, user, drawer_id)


@router.post("/drawers/{drawer_id}/count", response_model=DrawerOut)
async def count_closed(drawer_id: uuid.UUID, data: DrawerEnd, user: View, session: SessionDep) -> DrawerOut:
    """Add the count to a drawer that ended by itself overnight."""
    return await service.count_closed(session, user, drawer_id, data)


@router.get("/timecards", response_model=TimeEntryPage)
async def list_timecards(
    user: Timecards,
    session: SessionDep,
    user_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    date_from: SafeDate = None,
    date_to: SafeDate = None,
) -> TimeEntryPage:
    return await service.list_time_entries(
        session, user, user_id=user_id, branch_id=branch_id, date_from=date_from, date_to=date_to
    )


@router.put("/timecards/{entry_id}")
async def update_timecard(
    entry_id: uuid.UUID, data: TimeEntryUpdate, user: FixTimecards, session: SessionDep
) -> None:
    await service.update_time_entry(session, user, entry_id, data)


@router.delete("/timecards/{entry_id}")
async def delete_timecard(entry_id: uuid.UUID, user: FixTimecards, session: SessionDep) -> None:
    await service.delete_time_entry(session, user, entry_id)
