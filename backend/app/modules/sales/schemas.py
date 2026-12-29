import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

Qty = Annotated[Decimal, Field(gt=0, le=100_000, max_digits=12, decimal_places=3)]
Money = Annotated[Decimal, Field(ge=0, le=1_000_000, max_digits=12, decimal_places=2)]
Percent = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]


class Discount(BaseModel):
    kind: Literal["amount", "percent"] = "amount"
    value: Decimal = Field(ge=0, le=1_000_000, max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def _check(self) -> Discount:
        if self.kind == "percent" and self.value > 100:
            raise ValueError("A percent discount is 0 to 100.")
        return self


class PickedModifier(BaseModel):
    modifier_id: uuid.UUID
    # How many for one item, e.g. 2 extra coals.
    quantity: int = Field(default=1, ge=1, le=50)


class CartLine(BaseModel):
    variant_id: uuid.UUID
    quantity: Qty
    discount: Discount | None = None
    # What the cashier typed, for an item with price_type "variable". Not for other items.
    price: Annotated[Decimal, Field(gt=0, le=1_000_000, max_digits=12, decimal_places=2)] | None = None
    # Added to each one, from the item's modifier groups.
    modifiers: list[PickedModifier] = Field(default_factory=list, max_length=100)


class CartIn(BaseModel):
    lines: list[CartLine] = Field(min_length=1, max_length=200)
    customer_id: uuid.UUID | None = None
    discount: Discount | None = None
    tip: Money = Decimal(0)
    # Reward points the customer spends for money off (whole rewards only).
    redeem_points: int = Field(default=0, ge=0, le=10_000_000)


class TaxPart(BaseModel):
    name: str
    amount: Decimal


class OfferPart(BaseModel):
    """An automatic discount and what it took off."""

    name: str
    amount: Decimal


class LineModifier(BaseModel):
    """Added to each one of the line; `price` is for one of it and is inside the line's unit_price."""

    name: str
    # On receipts instead of `name`, if set.
    receipt_name: str | None = None
    price: Decimal
    quantity: int


class QuoteLine(BaseModel):
    variant_id: uuid.UUID
    product_name: str
    variant_name: str
    sku: str | None
    quantity: Decimal
    unit_price: Decimal
    discount: Decimal
    tax: Decimal
    total: Decimal
    age_restricted: bool
    track_stock: bool
    on_hand: Decimal | None
    # Automatic discounts on this line, by name.
    offers: list[str] = Field(default_factory=list)
    modifiers: list[LineModifier] = Field(default_factory=list)
    # Youngest buyer of an age-restricted item.
    minimum_age: int | None = None


class Quote(BaseModel):
    lines: list[QuoteLine]
    subtotal: Decimal
    # Everything taken off, automatic discounts (offers) included.
    discount: Decimal
    offers: list[OfferPart] = Field(default_factory=list)
    tax: Decimal
    taxes: list[TaxPart]
    tip: Decimal
    total: Decimal
    # What to collect when it's all paid in cash (rounded to the nickel if the shop does that).
    cash_total: Decimal
    needs_age_check: bool
    minimum_age: int
    customer_name: str | None = None
    # Reward points (when the shop has the add-on and a customer is on the sale).
    rewards_on: bool = False
    points_balance: int | None = None
    points_used: int = 0
    reward: Decimal = Decimal(0)
    points_earned: int = 0


class PaymentIn(BaseModel):
    method: str = Field(min_length=2, max_length=30)
    amount: Money
    # Cash: what the customer handed over (change is worked out).
    tendered: Money | None = None
    reference: Annotated[str, Field(max_length=60)] | None = None
    # Paid on this register's card machine: the approved card payment (method must be card).
    card_payment_id: uuid.UUID | None = None


class AgeCheckIn(BaseModel):
    # scanned: the text a scanner reads off the back of a US driver's license; entered: date of birth typed in.
    method: Literal["scanned", "entered"]
    birth_date: date | None = None
    license: Annotated[str, Field(max_length=4000)] | None = None


class CheckoutIn(CartIn):
    payments: list[PaymentIn] = Field(min_length=1, max_length=10)
    age: AgeCheckIn | None = None
    approval_pin: Annotated[str, Field(pattern=r"^\d{4}$")] | None = None
    note: Annotated[str, Field(max_length=500)] | None = None


class ReturnLineIn(BaseModel):
    line_id: uuid.UUID
    quantity: Qty
    restock: bool = True


class ReturnIn(BaseModel):
    lines: list[ReturnLineIn] = Field(min_length=1, max_length=200)
    payments: list[PaymentIn] = Field(min_length=1, max_length=10)
    approval_pin: Annotated[str, Field(pattern=r"^\d{4}$")] | None = None
    note: Annotated[str, Field(max_length=500)] | None = None


class EmailReceipt(BaseModel):
    email: Annotated[str, Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


class SaleLineOut(BaseModel):
    id: uuid.UUID
    variant_id: uuid.UUID | None
    product_name: str
    variant_name: str
    sku: str | None
    quantity: Decimal
    unit_price: Decimal
    discount: Decimal
    tax: Decimal
    total: Decimal
    cost: Decimal | None = None
    returned: Decimal
    restock: bool
    modifiers: list[LineModifier] = Field(default_factory=list)
    # On receipts instead of product_name, if set.
    receipt_name: str | None = None


class PaymentOut(BaseModel):
    method: str
    name: str
    amount: Decimal
    tendered: Decimal | None
    change: Decimal
    reference: str | None


class ReceiptShop(BaseModel):
    name: str
    location: str
    address: list[str]
    phone: str | None
    logo: str | None
    header: str
    footer: str
    return_policy: str
    show_logo: bool
    show_address: bool
    show_phone: bool
    show_cashier: bool
    show_tax_breakdown: bool
    show_barcode: bool
    # Print an item's (and a modifier's) alternate name, when it has one.
    use_alternate_names: bool = False


class SaleOut(BaseModel):
    id: uuid.UUID
    kind: str
    code: str
    # Sold while the internet was down: the number printed on the receipt, and what the owner should look at.
    offline_code: str | None = None
    review: list[dict[str, str]] = Field(default_factory=list)
    created_at: datetime
    branch_id: uuid.UUID
    branch_name: str
    register_name: str | None
    cashier: str | None
    customer_id: uuid.UUID | None
    customer_name: str | None
    customer_email: str | None
    original_id: uuid.UUID | None
    original_code: str | None
    returns: list[str]
    subtotal: Decimal
    discount: Decimal
    offers: list[OfferPart] = Field(default_factory=list)
    tax: Decimal
    taxes: list[TaxPart]
    tip: Decimal
    rounding: Decimal
    total: Decimal
    age_check: str | None
    approved_by: str | None
    note: str | None
    points_used: int = 0
    points_earned: int = 0
    reward: Decimal = Decimal(0)
    # The customer's points now (for the receipt), when the shop prints them.
    points_balance: int | None = None
    lines: list[SaleLineOut]
    payments: list[PaymentOut]
    receipt: ReceiptShop


class SaleRow(BaseModel):
    id: uuid.UUID
    kind: str
    code: str
    offline_code: str | None = None
    created_at: datetime
    branch_name: str
    cashier: str | None
    customer_name: str | None
    items: Decimal
    total: Decimal
    methods: list[str]
    has_returns: bool


class SalePage(BaseModel):
    items: list[SaleRow]
    total: int
    page: int
    page_size: int
    # Over everything that matches: sales minus returns.
    net: Decimal
    count_sales: int
    count_returns: int


class HoldIn(CartIn):
    name: Annotated[str, Field(max_length=60)] | None = None


class HeldSaleOut(BaseModel):
    id: uuid.UUID
    name: str | None
    customer_id: uuid.UUID | None
    customer_name: str | None = None
    summary: str
    item_count: Decimal
    total: Decimal
    cashier: str | None = None
    register_name: str | None = None
    created_at: datetime
    cart: CartIn
