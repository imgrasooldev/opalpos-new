import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field


class RewardEntryOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    kind: str
    points: int
    balance: int
    note: str | None
    sale_id: uuid.UUID | None
    sale_code: str | None
    by: str | None


class CustomerPoints(BaseModel):
    points: int
    # What the points are worth right now, in whole rewards.
    rewards: int
    value: str
    entries: list[RewardEntryOut]


class PointsAdjust(BaseModel):
    points: int = Field(ge=-1_000_000, le=1_000_000)
    note: Annotated[str, Field(min_length=2, max_length=200)]
