import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

# initial = what was there already when the item was added.
Reason = Literal["initial", "received", "returned", "recount", "damaged", "theft", "lost", "expired"]
# Also in the history: set when an item was added or imported.
HistoryReason = Literal[
    "received",
    "returned",
    "recount",
    "damaged",
    "theft",
    "lost",
    "expired",
    "initial",
    "import",
    "transfer_out",
    "transfer_in",
    "count",
    "purchase",
    "sale",
    "sale_return",
    "supplier_return",
]


class AdjustLine(BaseModel):
    variant_id: uuid.UUID
    # Received / returned: how many came in. Damaged / theft / lost: how many went. Recount: the new count.
    # Always in single units: 2 cartons of 10 = 20.
    quantity: Annotated[Decimal, Field(ge=0, le=10_000_000, max_digits=12, decimal_places=3)]
    # Received only: the batch's expiry date, so it shows on the Expiry page.
    expires_on: date | None = None
    # The batch's code, as printed on it.
    lot_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None
    # Initial / received only: what one cost. The item's purchase price becomes the average with
    # what was there, as when a purchase order comes in. Needs products.edit.
    # Up to 4 decimals: a carton's price shared over what is in it.
    unit_cost: Annotated[Decimal, Field(ge=0, le=1_000_000, max_digits=14, decimal_places=4)] | None = None
    # For this line alone; empty = the note for all of them.
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None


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
    # This location's own levels (only when one location is picked).
    restock_to: Decimal | None = None
    location_reorder_point: Decimal | None = None
    bin_location: str | None = None
    # On its way: open purchase orders and transfers in transit (to this location, or to any).
    incoming: Decimal = Decimal(0)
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


class SlowRow(BaseModel):
    variant_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    variant_name: str
    sku: str | None
    barcode: str | None
    category: str | None
    unit: str | None
    on_hand: Decimal
    price: Decimal
    # None for people who can't see costs, and for items without a cost.
    cost: Decimal | None
    value_at_cost: Decimal | None
    value_at_price: Decimal
    # None = never sold here.
    last_sold_at: datetime | None
    in_stock_since: datetime
    # Whole days since it last sold, or since it came in when that was later.
    idle_days: int


class SlowPage(BaseModel):
    """`total`, `units` and the values are for everything found, not only this page."""

    items: list[SlowRow]
    total: int
    page: int
    page_size: int
    days: int
    units: Decimal
    # Money stuck. None for people who can't see costs; items without a cost are not in it.
    value_at_cost: Decimal | None
    value_at_price: Decimal
    # How many of the items have no cost. None for people who can't see costs.
    without_cost: int | None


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


Qty = Annotated[Decimal, Field(ge=0, le=10_000_000, max_digits=12, decimal_places=3)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]


# ---------- per-location reorder points ----------


class ReorderLine(BaseModel):
    variant_id: uuid.UUID
    # Empty = use the item's own reorder point.
    reorder_point: Qty | None = None
    restock_to: Qty | None = None
    bin_location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None


class ReorderIn(BaseModel):
    branch_id: uuid.UUID
    lines: list[ReorderLine] = Field(min_length=1, max_length=500)


# ---------- transfers ----------

TransferStatus = Literal["draft", "in_transit", "received", "cancelled"]


class TransferLineIn(BaseModel):
    variant_id: uuid.UUID
    # Always in single units: 2 cartons of 10 = 20.
    quantity: Qty


class TransferIn(BaseModel):
    from_branch_id: uuid.UUID
    to_branch_id: uuid.UUID
    note: Note | None = None
    lines: list[TransferLineIn] = Field(min_length=1, max_length=500)
    send: bool = False  # create and send in one go


class TransferEdit(BaseModel):
    note: Note | None = None
    lines: list[TransferLineIn] | None = Field(default=None, min_length=1, max_length=500)


class ReceiveLine(BaseModel):
    variant_id: uuid.UUID
    received: Qty


class TransferReceive(BaseModel):
    # Leave out to receive everything that was sent.
    lines: list[ReceiveLine] | None = Field(default=None, max_length=500)
    note: Note | None = None


class ItemLine(BaseModel):
    variant_id: uuid.UUID
    product_name: str
    variant_name: str
    sku: str | None
    barcode: str | None
    unit: str | None


class TransferLineOut(ItemLine):
    quantity: Decimal
    received_quantity: Decimal | None
    # Stock at the sending location now (to check before sending).
    from_on_hand: Decimal


class TransferOut(BaseModel):
    id: uuid.UUID
    number: str
    status: TransferStatus
    from_branch_id: uuid.UUID
    from_name: str
    to_branch_id: uuid.UUID
    to_name: str
    note: str | None
    units: Decimal
    received_units: Decimal | None
    created_at: datetime
    created_by: str | None
    sent_at: datetime | None
    sent_by: str | None
    received_at: datetime | None
    received_by: str | None
    lines: list[TransferLineOut] = []


class TransferPage(BaseModel):
    items: list[TransferOut]
    total: int
    page: int
    page_size: int


# ---------- stock counts ----------

CountStatus = Literal["open", "done", "cancelled"]


class CountIn(BaseModel):
    branch_id: uuid.UUID
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    note: Note | None = None
    # Which items to count: a category, or every tracked item ("full count").
    category_id: uuid.UUID | None = None
    # Or pick items yourself (scan as you go); empty with no category = start empty and scan.
    variant_ids: list[uuid.UUID] | None = Field(default=None, max_length=5000)
    full: bool = False


class CountLineIn(BaseModel):
    variant_id: uuid.UUID
    counted: Qty | None  # in single units (2 cartons of 10 = 20); None = not counted yet


class CountSave(BaseModel):
    lines: list[CountLineIn] = Field(min_length=1, max_length=5000)


class CountScan(BaseModel):
    """One scan, or an item picked by hand. Both together: the code is saved as a barcode of that item."""

    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)] | None = None
    variant_id: uuid.UUID | None = None
    # How many more. Scanning a carton's barcode counts what it holds, this many times.
    quantity: Qty = Decimal(1)
    # True: `quantity` is the item's whole count, in single units, not more of it.
    replace: bool = False

    @model_validator(mode="after")
    def _something(self) -> Self:
        if self.code is None and self.variant_id is None:
            raise ValueError("Send a barcode or an item.")
        return self


class CountScanned(ItemLine):
    """The item that was scanned and where the count stands now."""

    counted: Decimal
    added: Decimal  # single units this scan added; below 0 when a count was typed lower
    pack_name: str | None  # the carton that was scanned
    pack_units: int | None
    decimals: bool
    items: int
    counted_items: int


class CountFinish(BaseModel):
    # Items on the count nobody counted: leave as they are, or set to zero (not found on the shelf).
    zero_uncounted: bool = False


class CountLineOut(ItemLine):
    counted: Decimal | None
    on_hand: Decimal  # the system figure now (or, once done, what it was when applied)
    difference: Decimal | None
    cost: Decimal | None  # only for people who see costs


class CountOut(BaseModel):
    id: uuid.UUID
    number: str
    name: str
    status: CountStatus
    branch_id: uuid.UUID
    branch_name: str
    note: str | None
    items: int
    counted_items: int
    created_at: datetime
    created_by: str | None
    finished_at: datetime | None
    finished_by: str | None
    # Sum of differences: units, and at cost (None when costs are hidden).
    units_difference: Decimal | None
    value_difference: Decimal | None
    lines: list[CountLineOut] = []


class CountPage(BaseModel):
    items: list[CountOut]
    total: int
    page: int
    page_size: int


# ---------- expiry and alerts ----------

ExpiryStatus = Literal["soon", "expired", "all"]


class ExpiryRow(BaseModel):
    id: uuid.UUID
    variant_id: uuid.UUID
    product_name: str
    variant_name: str
    sku: str | None
    branch_id: uuid.UUID
    branch_name: str
    lot_code: str | None
    expires_on: date
    days_left: int  # below 0 = already expired
    quantity: Decimal
    value: Decimal | None  # at cost; None for people who can't see costs


class ExpiryPage(BaseModel):
    items: list[ExpiryRow]
    total: int
    page: int
    page_size: int
    expired: int
    expiring_soon: int
    warn_days: int
    today: date


class LotEdit(BaseModel):
    expires_on: date
    lot_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None


class WriteOff(BaseModel):
    note: Note | None = None


class AlertSettings(BaseModel):
    expiry_warn_days: int = Field(default=30, ge=1, le=365)
    stock_alert_email: bool = True


class StockAlerts(BaseModel):
    """For the dashboard: what needs attention at your locations."""

    out_of_stock: int
    low_stock: int
    expiring_soon: int
    expired: int
    warn_days: int
