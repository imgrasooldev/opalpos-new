import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator

from app.core.phones import Phone
from app.modules.catalog.schemas import PackOut
from app.modules.inventory.schemas import ItemLine

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Qty = Annotated[Decimal, Field(gt=0, le=10_000_000, max_digits=12, decimal_places=3)]
Money = Annotated[Decimal, Field(ge=0, le=10_000_000, max_digits=12, decimal_places=2)]
OrderStatus = Literal["draft", "ordered", "partial", "received", "closed", "cancelled"]


def _blank_to_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


class SupplierIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    contact_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    phone: Phone = None
    email: EmailStr | None = None
    address: Text | None = None
    account_number: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None

    _email = field_validator("email", mode="before")(_blank_to_none)


class SupplierEdit(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)] | None = None
    contact_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    phone: Phone = None
    email: EmailStr | None = None
    address: Text | None = None
    account_number: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None
    is_active: bool | None = None

    _email = field_validator("email", mode="before")(_blank_to_none)


class SupplierOut(BaseModel):
    id: uuid.UUID
    name: str
    contact_name: str | None
    phone: str | None
    email: str | None
    address: str | None
    account_number: str | None
    notes: str | None
    is_active: bool
    open_orders: int
    credit: Decimal  # what the supplier owes the shop, to use on an order or to be paid back
    waiting_credit: Decimal  # sent back, and no credit given yet


class OrderPack(BaseModel):
    """What it is bought in, e.g. a carton of 10 for 95.00."""

    # e.g. "Carton".
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)] = "Pack"
    # How many single units it holds.
    units: int = Field(ge=2, le=100_000)
    cost: Money  # of one pack


class OrderLineIn(BaseModel):
    variant_id: uuid.UUID
    # Always in single units: 3 cartons of 10 = 30.
    quantity: Qty
    # Needed unless it is bought in packs.
    unit_cost: Money | None = None
    # Bought in packs: `quantity` must be whole packs, and the cost comes from here.
    pack: OrderPack | None = None


class OrderIn(BaseModel):
    supplier_id: uuid.UUID
    branch_id: uuid.UUID  # deliver to
    expected_on: date | None = None
    reference: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None
    note: Text | None = None
    shipping: Money = Decimal(0)
    lines: list[OrderLineIn] = Field(min_length=1, max_length=500)


class OrderEdit(BaseModel):
    supplier_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    expected_on: date | None = None
    reference: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None
    note: Text | None = None
    shipping: Money | None = None
    # Lines can change only while it's a draft.
    lines: list[OrderLineIn] | None = Field(default=None, min_length=1, max_length=500)


class ReceiveLine(BaseModel):
    variant_id: uuid.UUID
    # How many came, always in single units.
    received: Annotated[Decimal, Field(ge=0, le=10_000_000, max_digits=12, decimal_places=3)]
    unit_cost: Money | None = None  # the invoice price, if it differs from the order
    pack_cost: Money | None = None  # the same for one pack, on a line bought in packs
    # The batch's expiry date, for items that expire.
    expires_on: date | None = None
    # The batch's code, as printed on it.
    lot_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None


class OrderReceive(BaseModel):
    # Leave out to receive everything still to come.
    lines: list[ReceiveLine] | None = Field(default=None, max_length=500)
    # Update each item's cost to the average of the stock on hand and this delivery.
    update_cost: bool = True


class OrderLineOut(ItemLine):
    quantity: Decimal
    unit_cost: Decimal
    received_quantity: Decimal
    line_total: Decimal
    on_hand: Decimal  # at the delivery location now
    supplier_code: str | None = None
    # What it is bought in; quantities above are in single units all the same.
    pack: OrderPack | None = None
    # The item's packs, to choose from.
    packs: list[PackOut] = Field(default_factory=list)


class OrderOut(BaseModel):
    id: uuid.UUID
    number: str
    status: OrderStatus
    supplier_id: uuid.UUID
    supplier_name: str
    branch_id: uuid.UUID
    branch_name: str
    expected_on: date | None
    reference: str | None
    note: str | None
    shipping: Decimal
    subtotal: Decimal
    total: Decimal
    credit_used: Decimal  # supplier credit used on it; `total` is before this
    units: Decimal
    received_units: Decimal
    created_at: datetime
    created_by: str | None
    ordered_at: datetime | None
    received_at: datetime | None
    lines: list[OrderLineOut] = []


class OrderPage(BaseModel):
    items: list[OrderOut]
    total: int
    page: int
    page_size: int


class Suggestion(ItemLine):
    on_hand: Decimal
    reorder_point: Decimal | None  # null: none is set, the item is only sold out
    restock_to: Decimal | None
    suggested: Decimal
    unit_cost: Decimal | None
    on_order: Decimal  # already on open purchase orders or transfers in transit to this location
    supplier_id: uuid.UUID | None = None
    supplier_code: str | None = None
    packs: list[PackOut] = Field(default_factory=list)


class Forecast(ItemLine):
    """An item to order, from how fast it sells at the location."""

    on_hand: Decimal
    on_order: Decimal  # on draft or open purchase orders, or in transit to this location
    sold: Decimal  # in the days looked at, less what came back
    per_day: Decimal  # days with none left aren't counted
    days_left: Decimal | None  # how long what is on hand lasts; null = none sold lately
    low: bool  # at or below its reorder point
    suggested: Decimal  # how many to order, in single units; round it up to whole packs yourself
    unit_cost: Decimal | None
    supplier_id: uuid.UUID | None = None
    supplier_code: str | None = None
    packs: list[PackOut] = Field(default_factory=list)


class ReorderRequest(BaseModel):
    branch_id: uuid.UUID
    # Only these suppliers; empty = every supplier with low items.
    supplier_ids: list[uuid.UUID] | None = Field(default=None, max_length=200)


class ReorderResult(BaseModel):
    orders: list[OrderOut]
    without_supplier: int  # low items with no supplier set (left out)


Ref = Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
ReturnStatus = Literal["draft", "sent", "credited", "cancelled"]
ReturnReason = Literal["damaged", "defective", "expired", "recalled", "wrong_item", "not_selling", "other"]


class ReturnLineIn(BaseModel):
    variant_id: uuid.UUID
    # Always in single units: 2 cartons of 10 = 20.
    quantity: Qty
    # Leave out for the price on the purchase order, or else the item's cost.
    unit_cost: Money | None = None
    reason: ReturnReason = "other"


class ReturnIn(BaseModel):
    # Needed without `order_id`.
    supplier_id: uuid.UUID | None = None
    # The location the stock leaves. Needed without `order_id`.
    branch_id: uuid.UUID | None = None
    # The purchase order it came in with: no more than was received on it can go back.
    order_id: uuid.UUID | None = None
    reference: Ref | None = None  # the supplier's return number (RMA)
    note: Text | None = None
    lines: list[ReturnLineIn] = Field(min_length=1, max_length=500)
    # Send it now: the stock leaves at once. Otherwise it is a draft.
    send: bool = False


class ReturnEdit(BaseModel):
    reference: Ref | None = None
    note: Text | None = None
    # Lines can change only while it's a draft.
    lines: list[ReturnLineIn] | None = Field(default=None, min_length=1, max_length=500)


class ReturnCredit(BaseModel):
    # What the supplier gives. Leave out for the whole amount; 0 when they give nothing.
    amount: Money | None = None
    reference: Ref | None = None  # their credit memo number
    note: Text | None = None


class ReturnLineOut(ItemLine):
    quantity: Decimal
    unit_cost: Decimal
    line_total: Decimal
    reason: ReturnReason
    on_hand: Decimal  # at the location now


class ReturnOut(BaseModel):
    id: uuid.UUID
    number: str
    status: ReturnStatus
    supplier_id: uuid.UUID
    supplier_name: str
    branch_id: uuid.UUID
    branch_name: str
    order_id: uuid.UUID | None
    order_number: str | None
    reference: str | None
    note: str | None
    units: Decimal
    total: Decimal  # what it cost: the credit to expect
    credit: Decimal | None  # what the supplier gave; null = nothing decided yet
    created_at: datetime
    created_by: str | None
    sent_at: datetime | None
    sent_by: str | None
    credited_at: datetime | None
    lines: list[ReturnLineOut] = []


class ReturnPage(BaseModel):
    items: list[ReturnOut]
    total: int
    page: int
    page_size: int


class CreditIn(BaseModel):
    # added = credit that isn't from a return; used = taken off a bill; refunded = the supplier paid it out.
    kind: Literal["added", "used", "refunded"]
    amount: Annotated[Decimal, Field(gt=0, le=10_000_000, max_digits=12, decimal_places=2)]
    # Only with `used`: the purchase order it was used on, when there is one.
    order_id: uuid.UUID | None = None
    reference: Ref | None = None
    note: Text | None = None


class CreditOut(BaseModel):
    id: uuid.UUID
    kind: Literal["return", "added", "used", "refunded"]
    amount: Decimal  # below zero when it was used or paid out
    return_id: uuid.UUID | None
    return_number: str | None
    order_id: uuid.UUID | None
    order_number: str | None
    reference: str | None
    note: str | None
    created_at: datetime
    created_by: str | None


class CreditPage(BaseModel):
    balance: Decimal  # what the supplier owes the shop now
    items: list[CreditOut]
    total: int
    page: int
    page_size: int
