"""What a register keeps on the device, so it can sell while the internet is down."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field

from app.modules.sales.schemas import ReceiptShop
from app.modules.shop_settings.schemas import (
    AgeCheckSettings,
    ApprovalSettings,
    DrawerSettings,
    PaymentSettings,
)


class ItemRef(BaseModel):
    id: uuid.UUID
    # Changes when anything about the item changes here: its price, name, barcode, picture...
    version: str


class CategoryPick(BaseModel):
    id: uuid.UUID
    name: str
    parent_id: uuid.UUID | None
    color: str | None


class TaxHere(BaseModel):
    id: uuid.UUID
    name: str
    kind: str
    rate_type: str
    rate: Decimal
    included_in_price: bool


class OfferHere(BaseModel):
    id: uuid.UUID
    name: str
    kind: str
    value: Decimal
    buy_qty: int
    get_qty: int
    # Product and category ids it is for, sub-categories included; null = every item.
    covers: list[uuid.UUID] | None
    # In the shop's time zone, both days included. Days: 0 = Monday, empty = every day.
    starts_on: date | None
    ends_on: date | None
    days: list[int]
    from_time: str | None
    to_time: str | None


class PersonHere(BaseModel):
    id: uuid.UUID
    name: str
    # What they may do on this register, e.g. "sales.sell".
    permissions: list[str]


class RegisterData(BaseModel):
    register_id: uuid.UUID
    register_name: str
    branch_id: uuid.UUID
    branch_name: str
    currency: str
    timezone: str
    date_format: str
    time_format: str
    receipt: ReceiptShop
    payments: PaymentSettings
    # Tips are an add-on: off here when the shop doesn't have it, whatever `payments` says.
    tips_on: bool
    age_check: AgeCheckSettings
    approvals: ApprovalSettings
    drawer: DrawerSettings
    # In the order they are worked out and printed.
    taxes: list[TaxHere]
    # Oldest first: when two save the same, the first one is given.
    offers: list[OfferHere]
    categories: list[CategoryPick]
    # People with a PIN who work here. Never the PIN itself.
    people: list[PersonHere]
    # Everything sold here. Ask for the ones that are new or have another version; drop the ones not listed.
    items: list[ItemRef]


class RegisterDataOut(BaseModel):
    # Send it back as ?version= next time.
    version: str
    # For a device whose clock is wrong.
    server_time: datetime
    # Null when nothing changed since the version that was sent.
    data: RegisterData | None


class ItemsIn(BaseModel):
    ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=200)]


class VariantHere(BaseModel):
    id: uuid.UUID
    name: str
    option_values: list[str]
    sku: str | None
    barcode: str | None
    # What it sells at here (this location's price list, if it has one).
    price: Decimal
    # For tax charged per ml.
    volume_ml: Decimal | None


class ItemHere(ItemRef):
    name: str
    category_id: uuid.UUID | None
    option_names: list[str]
    unit: str | None
    # Off = whole numbers only.
    allow_decimal: bool
    age_restricted: bool
    track_stock: bool
    # Which taxes it gets; null = all of them, [] = none.
    tax_ids: list[uuid.UUID] | None
    # Small picture as a data: URL.
    thumbnail: str | None
    variants: list[VariantHere]


class ItemsOut(BaseModel):
    # In no set order. An id that isn't sold here any more is left out.
    items: list[ItemHere]
