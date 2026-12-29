"""Settings sections. Every field has a default, so a new shop works without saving anything."""

import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

# ---------- Receipts ----------


class ReceiptSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    header: str = Field(default="", max_length=300)
    footer: str = Field(default="Thank you for shopping with us!", max_length=300)
    return_policy: str = Field(default="", max_length=1000)
    show_logo: bool = True
    show_address: bool = True
    show_phone: bool = True
    show_cashier: bool = True
    show_tax_breakdown: bool = True
    # Barcode of the receipt number, scanned to find the sale for a return.
    show_barcode: bool = True
    # Print an item's alternate name, when it has one.
    use_alternate_names: bool = False
    # Offer email / text receipts at checkout, not only paper.
    offer_digital: bool = True


# ---------- Numbering ----------

DOCUMENTS = ("sale", "refund", "purchase_order", "transfer", "adjustment")


class NumberFormat(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prefix: str = Field(default="", max_length=8, pattern=r"^[A-Z0-9-]*$")
    include_year: bool = False
    digits: int = Field(default=5, ge=3, le=8)
    next_number: int = Field(default=1, ge=1, le=99_999_999)


def _number(prefix: str) -> NumberFormat:
    return NumberFormat(prefix=prefix)


class NumberingSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sale: NumberFormat = Field(default_factory=lambda: _number("S-"))
    refund: NumberFormat = Field(default_factory=lambda: _number("R-"))
    purchase_order: NumberFormat = Field(default_factory=lambda: _number("PO-"))
    transfer: NumberFormat = Field(default_factory=lambda: _number("TR-"))
    adjustment: NumberFormat = Field(default_factory=lambda: _number("ADJ-"))


# ---------- Payments ----------

BUILT_IN_METHODS = {
    "cash": "Cash",
    "card": "Card",
    "check": "Check",
    "gift_card": "Gift card",
    "store_credit": "Store credit",
}


class PaymentMethod(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=2, max_length=30, pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=1, max_length=30)
    enabled: bool = True


def _default_methods() -> list[PaymentMethod]:
    return [
        PaymentMethod(key=key, name=name, enabled=key in {"cash", "card"})
        for key, name in BUILT_IN_METHODS.items()
    ]


class TipSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    percents: list[int] = Field(default_factory=lambda: [15, 18, 20], min_length=1, max_length=3)
    allow_custom: bool = True

    @field_validator("percents")
    @classmethod
    def _percents(cls, value: list[int]) -> list[int]:
        if any(p < 1 or p > 100 for p in value):
            raise ValueError("Tip percents must be between 1 and 100.")
        return sorted(set(value))


class PaymentSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # In checkout order. Built-in keys can be turned off but not removed; custom ones ("custom_...") can.
    methods: list[PaymentMethod] = Field(default_factory=_default_methods, max_length=15)
    # Quick cash buttons in dollars.
    quick_cash: list[int] = Field(default_factory=lambda: [1, 5, 10, 20, 50, 100], max_length=8)
    # Round cash totals to the nearest 5 cents (the US stopped making pennies in 2025).
    cash_rounding: Literal["none", "nickel"] = "none"
    tips: TipSettings = Field(default_factory=TipSettings)

    @model_validator(mode="after")
    def _check(self) -> PaymentSettings:
        keys = [m.key for m in self.methods]
        if len(set(keys)) != len(keys):
            raise ValueError("Each payment method can be listed once.")
        missing = set(BUILT_IN_METHODS) - set(keys)
        if missing:
            raise ValueError(f"Built-in payment methods can't be removed: {', '.join(sorted(missing))}.")
        for method in self.methods:
            if method.key not in BUILT_IN_METHODS and not method.key.startswith("custom_"):
                raise ValueError("Custom payment method keys start with custom_.")
        if not any(m.enabled for m in self.methods):
            raise ValueError("Turn on at least one payment method.")
        if any(a < 1 or a > 1000 for a in self.quick_cash):
            raise ValueError("Quick cash buttons must be between $1 and $1,000.")
        self.quick_cash = sorted(set(self.quick_cash))
        return self


# ---------- Age verification ----------


class AgeCheckSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    # Federal minimum age for tobacco and vape products is 21 (Tobacco 21, 2019).
    minimum_age: int = Field(default=21, ge=18, le=25)
    # Ask on every sale, or only when the cart has an age-restricted product.
    when: Literal["every_sale", "restricted_items"] = "restricted_items"
    # Typing the date of birth by hand when the ID can't be scanned.
    allow_manual_entry: bool = True
    # Skip the check for a saved customer whose ID was already checked.
    remember_verified_customers: bool = True


# ---------- Notifications ----------


class AlertEmails(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    recipients: list[EmailStr] = Field(default_factory=list, max_length=10)


class AmountAlert(AlertEmails):
    over: Decimal = Field(default=Decimal("100"), ge=0, le=Decimal("100000"), decimal_places=2)


class NotificationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    daily_summary: AlertEmails = Field(default_factory=AlertEmails)
    low_stock: AlertEmails = Field(default_factory=AlertEmails)
    large_refund: AmountAlert = Field(default_factory=AmountAlert)
    # Drawer counted at closing differs from what it should hold by more than `over` dollars.
    cash_difference: AmountAlert = Field(default_factory=lambda: AmountAlert(over=Decimal("10")))

    @model_validator(mode="after")
    def _recipients(self) -> NotificationSettings:
        for alert in (self.daily_summary, self.low_stock, self.large_refund, self.cash_difference):
            if alert.enabled and not alert.recipients:
                raise ValueError("Add at least one email address for each alert you turn on.")
        return self


# ---------- Manager approval ----------


class ApprovalSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Taking cash out of the drawer (pay out) above this amount; 0 = every pay out.
    pay_out: bool = False
    pay_out_over: Decimal = Field(default=Decimal(0), ge=0, le=100000, decimal_places=2)
    # Ending a drawer whose count is off by more than this (over or short).
    cash_difference: bool = False
    cash_difference_over: Decimal = Field(default=Decimal(5), ge=0, le=100000, decimal_places=2)


# ---------- Cash drawer ----------


class DrawerSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Blind count: people who end or count a drawer don't see the expected cash, so the count is
    # honest; managers (registers.view) see it and the difference afterwards.
    blind_count: bool = False
    # Remind to move cash to the safe (a safe drop) once the drawer holds more than this; 0 = off.
    drop_over: Decimal = Field(default=Decimal(0), ge=0, le=100000, decimal_places=2)
    # Drawers still open at this time (the shop's time zone) end by themselves, every day.
    auto_close: bool = True
    auto_close_at: str = Field(default="00:00", pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    # Cash every drawer starts the day with. Set: the first PIN of the day starts the drawer with it.
    # None: the register asks for the amount.
    starting_cash: Decimal | None = Field(default=None, ge=0, le=100000, decimal_places=2)


# ---------- Reward points (an add-on) ----------


class RewardSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Points for every whole dollar the customer pays (before tax, after discounts and rewards).
    points_per_dollar: int = Field(default=1, ge=1, le=100)
    # A reward: this many points take reward_value dollars off. Customers spend whole rewards.
    reward_points: int = Field(default=100, ge=1, le=100_000)
    reward_value: Decimal = Field(default=Decimal(5), gt=0, le=Decimal(1000), decimal_places=2)
    # Print the points earned and the balance on the receipt.
    show_on_receipt: bool = True


Section = Literal[
    "receipt", "numbering", "payments", "age_check", "notifications", "approvals", "drawer", "rewards"
]
SECTIONS: dict[str, type[BaseModel]] = {
    "receipt": ReceiptSettings,
    "numbering": NumberingSettings,
    "payments": PaymentSettings,
    "age_check": AgeCheckSettings,
    "notifications": NotificationSettings,
    "approvals": ApprovalSettings,
    "drawer": DrawerSettings,
    "rewards": RewardSettings,
}


class ShopSettingsOut(BaseModel):
    receipt: ReceiptSettings
    numbering: NumberingSettings
    payments: PaymentSettings
    age_check: AgeCheckSettings
    approvals: ApprovalSettings
    drawer: DrawerSettings
    rewards: RewardSettings
    # Hidden (null) for people who can't edit settings.
    notifications: NotificationSettings | None


# ---------- Taxes ----------


class TaxRateIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    kind: Literal["sales", "excise"] = "sales"
    rate_type: Literal["percent", "per_unit", "per_ml"] = "percent"
    rate: Decimal = Field(gt=0, le=Decimal("1000"), decimal_places=4)
    included_in_price: bool = False
    all_locations: bool = True
    branch_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def _check(self) -> TaxRateIn:
        if self.kind == "sales" and self.rate_type != "percent":
            raise ValueError("Sales tax is a percent of the price.")
        if self.rate_type == "percent" and self.rate > 100:
            raise ValueError("A percent can't be more than 100.")
        if not self.all_locations and not self.branch_ids:
            raise ValueError("Pick at least one location, or apply it to all locations.")
        return self


class TaxRateUpdate(TaxRateIn):
    is_active: bool = True


class TaxRateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    kind: str
    rate_type: str
    rate: Decimal
    included_in_price: bool
    all_locations: bool
    branch_ids: list[uuid.UUID]
    is_active: bool
