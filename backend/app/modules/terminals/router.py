import uuid
from typing import Annotated

from fastapi import APIRouter, Header, status

from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.models import User
from app.modules.team.permissions import allowed
from app.modules.terminals import service
from app.modules.terminals.schemas import CardPaymentIn, CardPaymentOut, TerminalIn, TerminalOut

router = APIRouter(tags=["card machines"])

Edit = Annotated[User, allowed("registers.edit")]
DeviceToken = Annotated[str | None, Header(alias="X-Register-Token")]


@router.get("/card-terminals", response_model=list[TerminalOut])
async def list_terminals(user: CurrentUser, session: SessionDep) -> list[TerminalOut]:
    return await service.list_terminals(session, user)


@router.post("/card-terminals", response_model=TerminalOut, status_code=status.HTTP_201_CREATED)
async def add_terminal(data: TerminalIn, user: Edit, session: SessionDep) -> TerminalOut:
    return await service.add_terminal(session, user, data)


@router.put("/card-terminals/{terminal_id}", response_model=TerminalOut)
async def update_terminal(
    terminal_id: uuid.UUID, data: TerminalIn, user: Edit, session: SessionDep
) -> TerminalOut:
    return await service.update_terminal(session, user, terminal_id, data)


@router.delete("/card-terminals/{terminal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_terminal(terminal_id: uuid.UUID, user: Edit, session: SessionDep) -> None:
    await service.delete_terminal(session, user, terminal_id)


@router.get("/register/terminal", response_model=TerminalOut | None)
async def terminal_here(
    user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> TerminalOut | None:
    """The card machine next to this register, if it has one."""
    return await service.terminal_here(session, user, token)


@router.post("/register/card-payments", response_model=CardPaymentOut, status_code=status.HTTP_201_CREATED)
async def start_payment(
    data: CardPaymentIn, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> CardPaymentOut:
    """Send an amount to this register's card machine; ask for it again until it isn't waiting."""
    return await service.start_payment(session, user, token, data)


@router.get("/register/card-payments/{payment_id}", response_model=CardPaymentOut)
async def get_payment(
    payment_id: uuid.UUID, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> CardPaymentOut:
    return await service.get_payment(session, user, token, payment_id)


@router.post("/register/card-payments/{payment_id}/cancel", response_model=CardPaymentOut)
async def cancel_payment(
    payment_id: uuid.UUID, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> CardPaymentOut:
    return await service.cancel_payment(session, user, token, payment_id)


@router.post("/register/card-payments/{payment_id}/void", response_model=CardPaymentOut)
async def void_payment(
    payment_id: uuid.UUID, user: CurrentUser, session: SessionDep, token: DeviceToken = None
) -> CardPaymentOut:
    """Take back an approved payment that no sale used."""
    return await service.void_payment(session, user, token, payment_id)
