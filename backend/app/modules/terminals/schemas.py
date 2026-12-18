import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

Provider = Literal["simulator", "valor"]
Money = Annotated[Decimal, Field(gt=0, le=100_000, max_digits=12, decimal_places=2)]


class ValorSettings(BaseModel):
    # From the Valor portal: My Settings > Valor Connect.
    channel_id: str = Field(min_length=1, max_length=60)
    # The machine's EPI number (10 digits).
    epi: str = Field(pattern=r"^\d{10}$")


class TerminalIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    branch_id: uuid.UUID
    register_id: uuid.UUID | None = None
    provider: Provider
    settings: dict[str, str] = {}
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Give the card machine a name.")
        return value


class TerminalOut(BaseModel):
    id: uuid.UUID
    name: str
    branch_id: uuid.UUID
    branch_name: str
    register_id: uuid.UUID | None
    register_name: str | None
    provider: Provider
    provider_name: str
    settings: dict[str, str]
    is_active: bool
    # False when the provider still needs setting up on OpalPOS's side (e.g. Valor's certificates).
    ready: bool
    note: str | None = None


class CardPaymentIn(BaseModel):
    amount: Money


class CardPaymentOut(BaseModel):
    id: uuid.UUID
    terminal_name: str | None
    amount: Decimal
    status: Literal["waiting", "approved", "declined", "failed", "cancelled", "voided"]
    message: str | None
    card_brand: str | None
    last4: str | None
    auth_code: str | None
    created_at: datetime
    completed_at: datetime | None
