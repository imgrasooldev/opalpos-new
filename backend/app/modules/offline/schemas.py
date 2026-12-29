"""What a register keeps on the device, so it can sell while the internet is down."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.modules.catalog.schemas import ModifierPick, PackOut, PriceType, SavedDiscountOut
from app.modules.sales.schemas import Discount, Money, Qty, ReceiptShop, TaxPart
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
    sort_order: int = 0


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
    # In the order to show them.
    categories: list[CategoryPick]
    # In the order to ask for them. An item names its groups by id.
    modifier_groups: list[ModifierPick] = []
    # Discounts the cashier can pick by name.
    discounts: list[SavedDiscountOut] = []
    # People with a PIN who work here. Never the PIN itself.
    people: list[PersonHere]
    # Everything sold here. Ask for the ones that are new or have another version; drop the ones not listed.
    items: list[ItemRef]


class RegisterDataOut(BaseModel):
    # Send it back as ?version= next time.
    version: str
    # For a device whose clock is wrong.
    server_time: datetime
    # Receipts printed offline: this and six digits, e.g. "C2-000017".
    receipt_prefix: str
    # The next number, going by the sales that arrived. The device's own count wins when it is higher.
    next_receipt: int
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
    # Off = switched off by the shop: show it, but don't sell it.
    available: bool = True
    # Needs an ID check: the item does, or this variant alone. Go by this one, not the item's.
    age_restricted: bool = False
    # Its own small picture; null = the item's.
    thumbnail: str | None = None
    # Its cartons and other barcodes: one of these scanned = `units` of it.
    packs: list[PackOut] = []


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
    # On receipts instead of the name, when the receipt settings say so.
    alternate_name: str | None = None
    # Its button; null = its category's colour.
    color: str | None = None
    # variable = the cashier types the price.
    price_type: PriceType = "fixed"
    # Off = not among the buttons.
    show_on_pos: bool = True
    # Youngest buyer; null = the shop's age.
    minimum_age: int | None = None
    # Other categories it is also in.
    more_category_ids: list[uuid.UUID] = []
    modifier_group_ids: list[uuid.UUID] = []
    variants: list[VariantHere]


class ItemsOut(BaseModel):
    # In no set order. An id that isn't sold here any more is left out.
    items: list[ItemHere]


# ---------- sales made offline ----------


class OfflineModifier(BaseModel):
    modifier_id: uuid.UUID
    # As printed on the receipt.
    name: Annotated[str, Field(min_length=1, max_length=80)]
    # For one of it.
    price: Money = Decimal(0)
    # How many for one item.
    quantity: Annotated[int, Field(ge=1, le=50)] = 1


class OfflineLine(BaseModel):
    variant_id: uuid.UUID
    # As printed on the receipt.
    product_name: Annotated[str, Field(min_length=1, max_length=200)]
    variant_name: Annotated[str, Field(max_length=200)] = ""
    quantity: Qty
    # For one, its modifiers included.
    unit_price: Money
    modifiers: Annotated[list[OfflineModifier], Field(max_length=100)] = []
    # Everything taken off this line in dollars: offers, by hand, and its share of a discount on the cart.
    discount: Money = Decimal(0)
    # Tax added on top (not tax included in the price).
    tax: Money = Decimal(0)
    # What the cashier typed for this line, if anything. It is already in `discount`.
    hand_discount: Discount | None = None


class OfflineOffer(BaseModel):
    offer_id: uuid.UUID
    name: Annotated[str, Field(min_length=1, max_length=60)]
    amount: Money


class OfflineSale(BaseModel):
    """A finished sale, paid in cash. `total` = lines - discounts + tax + tip + rounding."""

    # Made by the app once per sale and kept: sending the same id again never makes a second sale.
    id: uuid.UUID
    # The number printed on the receipt: receipt_prefix and six digits, e.g. "C2-000017".
    receipt: Annotated[str, Field(pattern=r"^C\d{1,6}-\d{6}$")]
    # When, with its time zone (e.g. "2026-12-29T18:04:05Z").
    sold_at: AwareDatetime
    # From the data on the device when it was sold.
    register_id: uuid.UUID
    branch_id: uuid.UUID
    # Who was in with their PIN.
    user_id: uuid.UUID
    lines: Annotated[list[OfflineLine], Field(min_length=1, max_length=200)]
    # What the cashier typed for the whole cart, if anything. It is already in the lines' `discount`.
    hand_discount: Discount | None = None
    offers: Annotated[list[OfflineOffer], Field(max_length=50)] = []
    # Taxes on the receipt.
    taxes: Annotated[list[TaxPart], Field(max_length=50)] = []
    tip: Money = Decimal(0)
    # Cash rounding to the nickel, + or - a few cents.
    rounding: Annotated[Decimal, Field(ge=-1, le=1, decimal_places=2)] = Decimal(0)
    total: Money
    # What the customer handed over; the change is worked out.
    tendered: Money | None = None
    # How the ID was checked. Don't send the date of birth.
    age_check: Literal["scanned", "entered"] | None = None
    note: Annotated[str, Field(max_length=500)] | None = None


class OfflineSalesIn(BaseModel):
    sales: Annotated[list[OfflineSale], Field(min_length=1, max_length=50)]

    @model_validator(mode="after")
    def _once(self) -> OfflineSalesIn:
        if len({s.id for s in self.sales}) != len(self.sales):
            raise ValueError("Send each sale once.")
        return self


class OfflineSaleResult(BaseModel):
    id: uuid.UUID
    # saved / already: remove it from the queue. retry: send it again. refused: keep it and show it to a
    # manager; sending it again won't help.
    status: Literal["saved", "already", "retry", "refused"]
    # The shop's own number for it, e.g. S-00042.
    code: str | None = None
    # What the owner is asked to look at, e.g. "other_total". The sale is saved all the same.
    review: list[str] = []
    reason: str | None = None
    message: str | None = None


class OfflineSalesOut(BaseModel):
    # In the order they were sent.
    results: list[OfflineSaleResult]
