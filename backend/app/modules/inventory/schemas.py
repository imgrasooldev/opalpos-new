import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

Reason = Literal["received", "returned", "recount", "damaged", "theft", "lost"]
# Also in the history: set when an item was added or imported.
HistoryReason = Literal["received", "returned", "recount", "damaged", "theft", "lost", "initial", "import"]


class AdjustLine(BaseModel):
    variant_id: uuid.UUID
    # Received / returned: how many came in. Damaged / theft / lost: how many went. Recount: the new count.
    quantity: Annotated[Decimal, Field(ge=0, le=10_000_000, max_digits=12, decimal_places=3)]


class AdjustIn(BaseModel):
    branch_id: uuid.UUID
    reason: Reason
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None
    lines: list[AdjustLine] = Field(min_length=1, max_length=500)


class AdjustResult(BaseModel):
    changed: int


class StockRow(BaseModel):
    variant_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    variant_name: str
    sku: str | None
    barcode: str | None
    category: str | None
    unit: str | None
    on_hand: Decimal
    reorder_point: Decimal | None
    low: bool
    price: Decimal
    cost: Decimal | None
    value: Decimal | None
    by_location: dict[uuid.UUID, Decimal]


class StockPage(BaseModel):
    items: list[StockRow]
    total: int
    page: int
    page_size: int


class StockSummary(BaseModel):
    tracked: int
    out_of_stock: int
    low_stock: int
    units: Decimal
    # None for people who can't see costs.
    value_at_cost: Decimal | None
    value_at_price: Decimal


class HistoryRow(BaseModel):
    id: uuid.UUID
    created_at: datetime
    variant_id: uuid.UUID
    product_name: str
    variant_name: str
    sku: str | None
    location: str
    reason: str
    change: Decimal
    quantity_after: Decimal
    note: str | None
    user: str | None


class HistoryPage(BaseModel):
    items: list[HistoryRow]
    total: int
    page: int
    page_size: int
