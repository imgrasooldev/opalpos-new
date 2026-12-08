import uuid
from typing import Annotated

from fastapi import APIRouter, Response, status

from app.modules.auth.deps import CurrentUser, OwnerUser, SessionDep
from app.modules.auth.models import User
from app.modules.business import service
from app.modules.business.schemas import BranchCreate, BranchOut, BranchUpdate, BusinessOut, BusinessUpdate
from app.modules.team.permissions import allowed

router = APIRouter(tags=["business"])

EditSettings = Annotated[User, allowed("settings.edit")]
AddBranch = Annotated[User, allowed("branches.add")]
EditBranch = Annotated[User, allowed("branches.edit")]


@router.get("/business", response_model=BusinessOut)
async def get_business(user: CurrentUser, session: SessionDep) -> BusinessOut:
    return BusinessOut.model_validate(await service.get_business(session, user))


@router.patch("/business", response_model=BusinessOut)
async def update_business(data: BusinessUpdate, user: EditSettings, session: SessionDep) -> BusinessOut:
    """Needs settings.edit."""
    return BusinessOut.model_validate(await service.update_business(session, user, data))


@router.get("/business/export")
async def export_business(user: OwnerUser, session: SessionDep) -> Response:
    """Owner only: the shop's data as a ZIP of CSV files. Works even when the plan has ended."""
    from app.modules.business import export
    from app.modules.business.models import Business

    data = await export.export_zip(session, user.business_id, include_internal=False)
    business = await session.get(Business, user.business_id)
    assert business is not None
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{export.file_name(business)}"'},
    )


@router.get("/branches", response_model=list[BranchOut])
async def list_branches(user: CurrentUser, session: SessionDep) -> list[BranchOut]:
    return [BranchOut.model_validate(b) for b in await service.list_branches(session, user)]


@router.post("/branches", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
async def create_branch(data: BranchCreate, user: AddBranch, session: SessionDep) -> BranchOut:
    """Needs branches.add."""
    return BranchOut.model_validate(await service.create_branch(session, user, data))


@router.patch("/branches/{branch_id}", response_model=BranchOut)
async def update_branch(
    branch_id: uuid.UUID, data: BranchUpdate, user: EditBranch, session: SessionDep
) -> BranchOut:
    """Needs branches.edit. The last active branch can't be turned off."""
    return BranchOut.model_validate(await service.update_branch(session, user, branch_id, data))
