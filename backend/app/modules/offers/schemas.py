import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

Clock = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class OfferIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]
    kind: Literal["percent", "amount", "bundle", "buy_get"]
    value: Decimal = Field(gt=0, le=100_000, max_digits=12, decimal_places=2)
    buy_qty: int = Field(default=1, ge=1, le=100)
    get_qty: int = Field(default=0, ge=0, le=100)
    applies_to: Literal["all", "categories", "products"] = "all"
    target_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    branch_ids: list[uuid.UUID] | None = Field(default=None, max_length=500)
    starts_on: date | None = None
    ends_on: date | None = None
    days: list[Annotated[int, Field(ge=0, le=6)]] = Field(default_factory=list, max_length=7)
    from_time: Clock | None = None
    to_time: Clock | None = None
    is_active: bool = True

    @model_validator(mode="after")
    def _check(self) -> OfferIn:
        if self.kind in ("percent", "buy_get") and self.value > 100:
            raise ValueError("A percent is 1 to 100.")
        if self.kind == "bundle" and self.buy_qty < 2:
            raise ValueError("A deal like “2 for $30” needs at least 2 items.")
        if self.kind == "buy_get" and self.get_qty < 1:
            raise ValueError("Say how many items they get.")
        if self.applies_to != "all" and not self.target_ids:
            raise ValueError(f"Choose the {self.applies_to} it is for.")
        if self.branch_ids is not None and not self.branch_ids:
            raise ValueError("Choose at least one location.")
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("The last day is before the first day.")
        if (self.from_time is None) != (self.to_time is None):
            raise ValueError("Give both the start and end time.")
        if self.from_time is not None and self.from_time == self.to_time:
            raise ValueError("The start and end time are the same.")
        return self


class Target(BaseModel):
    id: uuid.UUID
    name: str


class OfferOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: str
    value: Decimal
    buy_qty: int
    get_qty: int
    applies_to: str
    targets: list[Target]
    branch_ids: list[uuid.UUID] | None
    # Location names; empty = everywhere.
    locations: list[str]
    starts_on: date | None
    ends_on: date | None
    days: list[int]
    from_time: str | None
    to_time: str | None
    is_active: bool
    # on | scheduled | ended | off
    status: str
    # Sales it was given on, and the money it took off.
    sales: int
    saved: Decimal
