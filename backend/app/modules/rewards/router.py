import uuid

from fastapi import APIRouter

from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.rewards import service
from app.modules.rewards.schemas import CustomerPoints, PointsAdjust

router = APIRouter(tags=["reward points"])


@router.get("/customers/{customer_id}/points", response_model=CustomerPoints)
async def points(customer_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> CustomerPoints:
    """The customer's points and their history, newest first."""
    return await service.history(session, user, customer_id)


@router.post("/customers/{customer_id}/points", response_model=CustomerPoints)
async def adjust(
    customer_id: uuid.UUID, data: PointsAdjust, user: CurrentUser, session: SessionDep
) -> CustomerPoints:
    """Add (+) or take off (-) points by hand; needs customers.edit and the Reward points add-on."""
    return await service.adjust(session, user, customer_id, data)
