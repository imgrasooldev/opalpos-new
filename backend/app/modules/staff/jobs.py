"""Jobs and hourly pay (as on Toast and Square).

A shop lists its jobs with their usual hourly rate; a person does one or more of them, optionally at
their own rate. Clocking in picks the job, and the shift keeps that job and rate, so a later raise
doesn't change past pay. Rates are only shown to people with pay.view and changed with pay.edit.
"""

import uuid
from decimal import Decimal

from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.registers.models import TimeEntry
from app.modules.staff.models import Job, UserJob
from app.modules.team.permissions import can

MAX_JOBS = 50
MAX_JOBS_PER_PERSON = 10
Rate = Field(default=None, ge=0, le=1000, decimal_places=2)


class JobIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    hourly_rate: Decimal | None = Rate


class JobUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    hourly_rate: Decimal | None = Rate
    is_active: bool | None = None


class JobOut(BaseModel):
    id: uuid.UUID
    name: str
    # Null for people without pay.view.
    hourly_rate: Decimal | None
    people: int
    is_active: bool


class PersonJobIn(BaseModel):
    job_id: uuid.UUID
    # Their own rate; null = the job's rate.
    hourly_rate: Decimal | None = Rate


class PersonJob(BaseModel):
    job_id: uuid.UUID
    name: str
    # Their own rate when set (null for people without pay.view).
    hourly_rate: Decimal | None
    # What they are paid: their rate, else the job's (null without pay.view).
    pay_rate: Decimal | None


class JobChoice(BaseModel):
    id: uuid.UUID
    name: str


async def _job(session: AsyncSession, business_id: uuid.UUID, job_id: uuid.UUID) -> Job:
    job = await session.get(Job, job_id)
    if job is None or job.business_id != business_id:
        raise AppError(404, "not_found", "Job not found.")
    return job


async def _check_name(
    session: AsyncSession, business_id: uuid.UUID, name: str, skip: uuid.UUID | None
) -> None:
    query = select(Job.id).where(Job.business_id == business_id, func.lower(Job.name) == name.lower())
    if skip:
        query = query.where(Job.id != skip)
    if await session.scalar(query):
        raise AppError(409, "name_taken", "You already have a job with this name.")


async def _need_pay_edit(session: AsyncSession, actor: User) -> None:
    if not await can(session, actor, "pay.edit"):
        raise AppError(403, "forbidden", "You don't have permission to set pay rates.")


async def _rows(session: AsyncSession, actor: User, jobs: list[Job]) -> list[JobOut]:
    show = await can(session, actor, "pay.view")
    counts = dict(
        (
            await session.execute(
                select(UserJob.job_id, func.count(UserJob.user_id))
                .join(User, User.id == UserJob.user_id)
                .where(UserJob.job_id.in_([j.id for j in jobs]), User.is_active)
                .group_by(UserJob.job_id)
            )
        ).all()
    )
    return [
        JobOut(
            id=j.id,
            name=j.name,
            hourly_rate=j.hourly_rate if show else None,
            people=counts.get(j.id, 0),
            is_active=j.is_active,
        )
        for j in jobs
    ]


async def list_jobs(session: AsyncSession, actor: User) -> list[JobOut]:
    jobs = (
        await session.scalars(
            select(Job).where(Job.business_id == actor.business_id).order_by(Job.is_active.desc(), Job.name)
        )
    ).all()
    return await _rows(session, actor, list(jobs))


async def create_job(session: AsyncSession, actor: User, data: JobIn) -> JobOut:
    name = data.name.strip()
    await _check_name(session, actor.business_id, name, None)
    if data.hourly_rate is not None:
        await _need_pay_edit(session, actor)
    count = await session.scalar(select(func.count(Job.id)).where(Job.business_id == actor.business_id))
    if (count or 0) >= MAX_JOBS:
        raise AppError(422, "too_many", f"A business can have up to {MAX_JOBS} jobs.")
    job = Job(business_id=actor.business_id, name=name, hourly_rate=data.hourly_rate)
    session.add(job)
    await session.commit()
    return (await _rows(session, actor, [job]))[0]


async def update_job(session: AsyncSession, actor: User, job_id: uuid.UUID, data: JobUpdate) -> JobOut:
    job = await _job(session, actor.business_id, job_id)
    if data.name is not None:
        await _check_name(session, actor.business_id, data.name.strip(), job.id)
        job.name = data.name.strip()
    if "hourly_rate" in data.model_fields_set and data.hourly_rate != job.hourly_rate:
        await _need_pay_edit(session, actor)
        job.hourly_rate = data.hourly_rate
    if data.is_active is not None:
        job.is_active = data.is_active
    await session.commit()
    return (await _rows(session, actor, [job]))[0]


async def delete_job(session: AsyncSession, actor: User, job_id: uuid.UUID) -> None:
    job = await _job(session, actor.business_id, job_id)
    used = await session.scalar(select(TimeEntry.id).where(TimeEntry.job_id == job.id).limit(1))
    if used:
        raise AppError(
            409,
            "has_shifts",
            "Shifts were worked in this job, so it stays for the record. Turn it off instead.",
        )
    await session.execute(delete(UserJob).where(UserJob.job_id == job.id))
    await session.delete(job)
    await session.commit()


async def set_person_jobs(
    session: AsyncSession, actor: User, user_id: uuid.UUID, items: list[PersonJobIn]
) -> list[PersonJob]:
    person = await session.get(User, user_id)
    if person is None or person.business_id != actor.business_id:
        raise AppError(404, "not_found", "User not found.")
    if len(items) > MAX_JOBS_PER_PERSON:
        raise AppError(422, "too_many", f"A person can have up to {MAX_JOBS_PER_PERSON} jobs.")
    wanted = {i.job_id: i.hourly_rate for i in items}
    if wanted:
        found = set(
            await session.scalars(
                select(Job.id).where(Job.business_id == actor.business_id, Job.id.in_(wanted))
            )
        )
        if found != set(wanted):
            raise AppError(422, "bad_job", "Pick jobs of your own business.")
    current = {
        j: r
        for j, r in await session.execute(
            select(UserJob.job_id, UserJob.hourly_rate).where(UserJob.user_id == person.id)
        )
    }
    if any(rate is not None and current.get(job) != rate for job, rate in wanted.items()) or any(
        rate is not None and job not in wanted for job, rate in current.items()
    ):
        await _need_pay_edit(session, actor)
    await session.execute(delete(UserJob).where(UserJob.user_id == person.id))
    for job_id, rate in wanted.items():
        session.add(UserJob(user_id=person.id, job_id=job_id, hourly_rate=rate))
    await session.commit()
    return (await jobs_of(session, actor, [person.id])).get(person.id, [])


async def jobs_of(
    session: AsyncSession, actor: User, user_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[PersonJob]]:
    if not user_ids:
        return {}
    show = await can(session, actor, "pay.view")
    found: dict[uuid.UUID, list[PersonJob]] = {}
    rows = await session.execute(
        select(UserJob.user_id, Job.id, Job.name, UserJob.hourly_rate, Job.hourly_rate)
        .join(Job, Job.id == UserJob.job_id)
        .where(UserJob.user_id.in_(user_ids))
        .order_by(Job.name)
    )
    for user_id, job_id, name, own, usual in rows.all():
        found.setdefault(user_id, []).append(
            PersonJob(
                job_id=job_id,
                name=name,
                hourly_rate=own if show else None,
                pay_rate=(own if own is not None else usual) if show else None,
            )
        )
    return found


async def choices_for(session: AsyncSession, user: User) -> list[JobChoice]:
    """The jobs this person can clock in as (open jobs only)."""
    rows = await session.execute(
        select(Job.id, Job.name)
        .join(UserJob, UserJob.job_id == Job.id)
        .where(UserJob.user_id == user.id, Job.is_active)
        .order_by(Job.name)
    )
    return [JobChoice(id=i, name=n) for i, n in rows.all()]


async def pick_for_clock_in(
    session: AsyncSession, user: User, job_id: uuid.UUID | None
) -> tuple[uuid.UUID | None, Decimal | None]:
    """(job, hourly rate) for a new shift; 409 pick_job when they have several and chose none."""
    choices = await choices_for(session, user)
    if not choices:
        return None, None
    if job_id is None:
        if len(choices) > 1:
            raise AppError(409, "pick_job", "Pick the job you're working.")
        job_id = choices[0].id
    elif job_id not in {c.id for c in choices}:
        raise AppError(422, "bad_job", "Pick one of your jobs.")
    own, usual = (
        await session.execute(
            select(UserJob.hourly_rate, Job.hourly_rate)
            .join(Job, Job.id == UserJob.job_id)
            .where(UserJob.user_id == user.id, UserJob.job_id == job_id)
        )
    ).one()
    return job_id, own if own is not None else usual


async def forget_person(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(delete(UserJob).where(UserJob.user_id == user_id))
