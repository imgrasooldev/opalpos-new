import uuid

from fastapi import APIRouter, status

from app.modules.auth.deps import CurrentUser, ManagerUser, OwnerUser, SessionDep
from app.modules.business import service
from app.modules.business.schemas import BranchCreate, BranchOut, BranchUpdate, BusinessOut, BusinessUpdate

router = APIRouter(tags=["business"])


@router.get("/business", response_model=BusinessOut)
async def get_business(user: CurrentUser, session: SessionDep) -> BusinessOut:
    return BusinessOut.model_validate(await service.get_business(session, user))


@router.patch("/business", response_model=BusinessOut)
async def update_business(data: BusinessUpdate, user: OwnerUser, session: SessionDep) -> BusinessOut:
    """Owner only."""
    return BusinessOut.model_validate(await service.update_business(session, user, data))


@router.get("/branches", response_model=list[BranchOut])
async def list_branches(user: CurrentUser, session: SessionDep) -> list[BranchOut]:
    return [BranchOut.model_validate(b) for b in await service.list_branches(session, user)]


@router.post("/branches", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
async def create_branch(data: BranchCreate, user: OwnerUser, session: SessionDep) -> BranchOut:
    """Owner only."""
    return BranchOut.model_validate(await service.create_branch(session, user, data))


@router.patch("/branches/{branch_id}", response_model=BranchOut)
async def update_branch(
    branch_id: uuid.UUID, data: BranchUpdate, user: ManagerUser, session: SessionDep
) -> BranchOut:
    """Owner or manager. The last active branch can't be turned off."""
    return BranchOut.model_validate(await service.update_branch(session, user, branch_id, data))
