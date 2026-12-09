"""The public sign-up page: customers join a shop's list from a QR code at the counter."""

from fastapi import APIRouter, status

from app.modules.auth.deps import SessionDep
from app.modules.customers import service
from app.modules.customers.schemas import SignupIn, SignupInfo

router = APIRouter(prefix="/stores", tags=["stores"])


@router.get("/{slug}/join", response_model=SignupInfo)
async def signup_info(slug: str, session: SessionDep) -> SignupInfo:
    return await service.signup_info(session, slug)


@router.post("/{slug}/join", status_code=status.HTTP_204_NO_CONTENT)
async def signup(slug: str, data: SignupIn, session: SessionDep) -> None:
    """21+ only. Answers the same whether or not the person was already a customer."""
    await service.signup(session, slug, data)
