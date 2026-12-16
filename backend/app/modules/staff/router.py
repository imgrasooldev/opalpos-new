import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Response, status

from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.models import User
from app.modules.staff import jobs, service
from app.modules.staff.schemas import DepartmentIn, DepartmentOut, DepartmentUpdate, MoveOut, TransferIn
from app.modules.team.permissions import allowed

router = APIRouter(tags=["staff"])

EditBranch = Annotated[User, allowed("branches.edit")]
ViewUsers = Annotated[User, allowed("users.view")]
EditUsers = Annotated[User, allowed("users.edit")]


@router.get("/departments", response_model=list[DepartmentOut])
async def list_departments(user: CurrentUser, session: SessionDep) -> list[DepartmentOut]:
    return await service.list_departments(session, user)


@router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
async def create_department(data: DepartmentIn, user: EditBranch, session: SessionDep) -> DepartmentOut:
    """Needs branches.edit."""
    return await service.create_department(session, user, data)


@router.patch("/departments/{department_id}", response_model=DepartmentOut)
async def update_department(
    department_id: uuid.UUID, data: DepartmentUpdate, user: EditBranch, session: SessionDep
) -> DepartmentOut:
    return await service.update_department(session, user, department_id, data)


@router.delete("/departments/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_department(department_id: uuid.UUID, user: EditBranch, session: SessionDep) -> Response:
    await service.delete_department(session, user, department_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/team/users/{user_id}/transfer", response_model=MoveOut, status_code=status.HTTP_201_CREATED)
async def transfer(user_id: uuid.UUID, data: TransferIn, user: EditUsers, session: SessionDep) -> MoveOut:
    """Move a person to another location and/or department, now or from a later date. Needs users.edit."""
    return await service.transfer(session, user, user_id, data)


@router.get("/team/transfers", response_model=list[MoveOut])
async def list_moves(user: ViewUsers, session: SessionDep, user_id: uuid.UUID | None = None) -> list[MoveOut]:
    return await service.list_moves(session, user, user_id)


@router.post("/team/transfers/{move_id}/cancel", response_model=MoveOut)
async def cancel_move(move_id: uuid.UUID, user: EditUsers, session: SessionDep) -> MoveOut:
    return await service.cancel_move(session, user, move_id)


# ---------- jobs ----------

ViewPeople = Annotated[User, allowed("users.view")]


@router.get("/jobs", response_model=list[jobs.JobOut])
async def list_jobs(user: ViewPeople, session: SessionDep) -> list[jobs.JobOut]:
    """Rates only for people with pay.view."""
    return await jobs.list_jobs(session, user)


@router.post("/jobs", response_model=jobs.JobOut, status_code=status.HTTP_201_CREATED)
async def create_job(data: jobs.JobIn, user: EditUsers, session: SessionDep) -> jobs.JobOut:
    """Needs users.edit (and pay.edit to set a rate)."""
    return await jobs.create_job(session, user, data)


@router.patch("/jobs/{job_id}", response_model=jobs.JobOut)
async def update_job(
    job_id: uuid.UUID, data: jobs.JobUpdate, user: EditUsers, session: SessionDep
) -> jobs.JobOut:
    return await jobs.update_job(session, user, job_id, data)


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job(job_id: uuid.UUID, user: EditUsers, session: SessionDep) -> Response:
    await jobs.delete_job(session, user, job_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/team/users/{user_id}/jobs", response_model=list[jobs.PersonJob])
async def set_person_jobs(
    user_id: uuid.UUID,
    data: Annotated[list[jobs.PersonJobIn], Body(max_length=jobs.MAX_JOBS_PER_PERSON)],
    user: EditUsers,
    session: SessionDep,
) -> list[jobs.PersonJob]:
    """Replace a person's jobs. Needs users.edit (and pay.edit to set their own rates)."""
    return await jobs.set_person_jobs(session, user, user_id, data)
