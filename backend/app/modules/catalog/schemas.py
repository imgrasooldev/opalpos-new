"""Request and response shapes for the item library."""

import re
import uuid
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from app.modules.business.schemas import LOGO_PATTERN

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Money = Annotated[Decimal, Field(ge=0, le=1_000_000, max_digits=12, decimal_places=2)]
Quantity = Annotated[Decimal, Field(ge=0, le=10_000_000, max_digits=12, decimal_places=3)]
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
CODE = re.compile(r"^[A-Za-z0-9._/-]+$")
MAX_VARIANTS = 250
IMAGE_CHARS = 400_000
THUMB_CHARS = 40_000


def _blank(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


# ---------- Categories, brands, units, options, price lists ----------


class CategoryIn(BaseModel):
    name: Name
    parent_id: uuid.UUID | None = None
    color: str | None = None

    @field_validator("color")
    @classmethod
    def _color(cls, value: str | None) -> str | None:
        value = _blank(value)
        if value and not COLOR.match(value):
            raise ValueError("Use a colour like #3056D3.")
        return value.upper() if value else None


class CategoryOut(BaseModel):
    id: uuid.UUID
    name: str
    parent_id: uuid.UUID | None
    color: str | None
    products: int
    sort_order: int = 0


class BrandIn(BaseModel):
    name: Name
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None


class BrandOut(BaseModel):
    id: uuid.UUID
    name: str
    note: str | None
    products: int


class UnitIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    abbreviation: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10)]
    allow_decimal: bool = False


class UnitOut(BaseModel):
    id: uuid.UUID
    name: str
    abbreviation: str
    allow_decimal: bool
    products: int


OptionValue = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class OptionIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    values: list[OptionValue] = Field(min_length=1, max_length=200)

    @field_validator("values")
    @classmethod
    def _unique(cls, values: list[str]) -> list[str]:
        seen = {v.lower() for v in values}
        if len(seen) != len(values):
            raise ValueError("Each value can be listed once.")
        return values


class OptionOut(BaseModel):
    id: uuid.UUID
    name: str
    values: list[str]


class LabelIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    show_in_reports: bool = False


class LabelOut(BaseModel):
    id: uuid.UUID
    name: str
    show_in_reports: bool
    products: int


class SavedDiscountIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    kind: Literal["percent", "amount"] = "percent"
    value: Decimal = Field(gt=0, le=1_000_000, max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def _check(self) -> SavedDiscountIn:
        if self.kind == "percent" and self.value > 100:
            raise ValueError("A percent discount is 0 to 100.")
        return self


class SavedDiscountOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: str
    value: Decimal


class ModifierIn(BaseModel):
    name: Name
    alternate_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    # Added to the item's price.
    price: Money = Decimal(0)
    available: bool = True


class ModifierRowIn(ModifierIn):
    # Leave out for a new one.
    id: uuid.UUID | None = None


class ModifierOut(BaseModel):
    id: uuid.UUID
    name: str
    alternate_name: str | None
    price: Decimal
    available: bool


class ModifierGroupIn(BaseModel):
    name: Name
    # How many must / may be picked; max null = any number. The same one can be picked more than once.
    min_required: int = Field(default=0, ge=0, le=50)
    max_allowed: int | None = Field(default=None, ge=1, le=50)
    # Ask by itself when the item is added to a sale.
    show_by_default: bool = True
    # The whole list, in order; left out = keep them as they are.
    modifiers: list[ModifierRowIn] | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _limits(self) -> ModifierGroupIn:
        if self.max_allowed is not None and self.max_allowed < self.min_required:
            raise ValueError("The most that can be picked is less than what is required.")
        return self


class ModifierPick(BaseModel):
    """A group as the register needs it."""

    id: uuid.UUID
    name: str
    min_required: int
    max_allowed: int | None
    show_by_default: bool
    modifiers: list[ModifierOut]


class ModifierGroupOut(ModifierPick):
    products: int


class GroupProductsIn(BaseModel):
    add: list[uuid.UUID] = Field(default_factory=list, max_length=1000)
    remove: list[uuid.UUID] = Field(default_factory=list, max_length=1000)


class OrderIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class AvailabilityIn(BaseModel):
    available: bool


class PriceListIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None
    is_active: bool = True


class PriceListFill(BaseModel):
    # Against the normal price: -15 is 15% lower, 10 is 10% higher, 0 is the same.
    percent: Decimal = Field(ge=-95, le=500, max_digits=6, decimal_places=2)
    # Only this category (with what is under it); null = every item.
    category_id: uuid.UUID | None = None
    # Leave the prices already on the list, fill only what isn't there.
    only_missing: bool = False


class GroupPrice(BaseModel):
    """One item in the table of a selling price group."""

    variant_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    variant_name: str
    sku: str | None
    normal: Decimal
    # null = not in the group: it sells at the normal price.
    price: Decimal | None


class GroupPricePage(BaseModel):
    items: list[GroupPrice]
    total: int
    page: int
    page_size: int


class GroupPriceIn(BaseModel):
    variant_id: uuid.UUID
    # null takes the item out of the group: back to the normal price.
    price: Decimal | None = Field(gt=0, le=1_000_000, max_digits=12, decimal_places=2)


class GroupPricesIn(BaseModel):
    prices: list[GroupPriceIn] = Field(min_length=1, max_length=1000)


class PriceListFilled(BaseModel):
    variants: int


class BarcodesIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=1000)


class PriceListOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    is_active: bool
    items: int
    # Locations that sell at this list's prices.
    branch_ids: list[uuid.UUID]
    locations: list[str]


# ---------- Products ----------


PriceType = Literal["fixed", "variable", "per_unit"]


def _picture_url(value: str | None) -> str | None:
    value = _blank(value)
    if value and not LOGO_PATTERN.match(value):
        raise ValueError("Use a PNG, JPG or WebP picture.")
    return value


Shelf = Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
VARIANT_IMAGE_CHARS = 120_000


def _clean_code(value: str | None) -> str | None:
    value = _blank(value)
    if value and not CODE.match(value):
        raise ValueError("Use letters, numbers, dot, dash, slash or underscore only.")
    return value


class PackIn(BaseModel):
    """A pack of the variant, e.g. a carton of 10: scanning its barcode means `units` of it.
    With `units` 1 it is another barcode of the same item."""

    # e.g. "Carton". Left out = "Pack of 10".
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    # How many single units it holds. 1 = just another barcode, which is then needed.
    units: int = Field(default=1, ge=1, le=100_000)
    # Letters, numbers, dot, dash, slash or underscore. A pack can go without.
    barcode: str | None = Field(default=None, max_length=40)

    @field_validator("barcode")
    @classmethod
    def _code(cls, value: str | None) -> str | None:
        return _clean_code(value)

    @model_validator(mode="after")
    def _check(self) -> PackIn:
        if self.units == 1:
            if not self.barcode:
                raise ValueError("Enter the other barcode, or how many the pack holds.")
            self.name = None
        elif not self.name:
            self.name = f"Pack of {self.units}"
        return self


class PackOut(BaseModel):
    name: str | None
    # How many single units it holds; 1 = just another barcode.
    units: int
    barcode: str | None


class VariantIn(BaseModel):
    # Leave out for a new variant; an existing variant keeps its id, stock and history.
    id: uuid.UUID | None = None
    # One for each of the item's option_names, in the same order, e.g. ["Mint", "50 ml"].
    option_values: list[OptionValue] = Field(default_factory=list, max_length=3)
    sku: str | None = Field(default=None, max_length=40)
    barcode: str | None = Field(default=None, max_length=40)
    price: Money
    cost: Money | None = None
    volume_ml: Annotated[Decimal, Field(gt=0, le=10_000, max_digits=8, decimal_places=2)] | None = None
    reorder_point: Quantity | None = None
    supplier_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None
    is_active: bool = True
    # Off = can't be sold for now. Left out = as it is.
    available: bool = True
    # Needs an ID check, also when the item as a whole doesn't. Left out = as it is.
    age_restricted: bool = False
    # Its own picture as a data: URL, up to 320 px; null = the item's picture. Left out = as it is.
    image: Annotated[str, StringConstraints(max_length=VARIANT_IMAGE_CHARS)] | None = None
    # The same picture, up to 96 px. Send it together with `image`.
    thumbnail: Annotated[str, StringConstraints(max_length=THUMB_CHARS)] | None = None
    # Where it sits at each location (location id -> e.g. "A2 / 1 / 3" for rack, row and position).
    shelves: dict[uuid.UUID, Shelf] = Field(default_factory=dict, max_length=200)
    # Only for a new variant: stock on hand to start with, per location id.
    stock: dict[uuid.UUID, Quantity] = Field(default_factory=dict, max_length=200)
    # Price on each price list (price list id -> price). Missing = the normal price.
    prices: dict[uuid.UUID, Money] = Field(default_factory=dict, max_length=200)
    # Cartons and other barcodes: the whole list. Left out = as they are; [] = none.
    packs: list[PackIn] = Field(default_factory=list, max_length=30)

    @field_validator("sku", "barcode")
    @classmethod
    def _code(cls, value: str | None) -> str | None:
        return _clean_code(value)

    def barcodes(self) -> list[str]:
        return [code for code in (self.barcode, *(p.barcode for p in self.packs)) if code]

    @field_validator("image", "thumbnail")
    @classmethod
    def _picture(cls, value: str | None) -> str | None:
        return _picture_url(value)


class ProductIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] | None = None
    category_id: uuid.UUID | None = None
    brand_id: uuid.UUID | None = None
    unit_id: uuid.UUID | None = None
    image: str | None = None
    thumbnail: str | None = None
    # What its variants differ in, e.g. ["Flavor", "Size"]. [] = one variant, no options.
    option_names: list[OptionValue] = Field(default_factory=list, max_length=3)
    # The whole item needs an ID check. Off = only the variants that say so themselves.
    age_restricted: bool = True
    # Off = its stock is not counted.
    track_stock: bool = True
    # None = every tax the shop charges; [] = no tax.
    tax_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)
    # Off = sold only at the locations in branch_ids.
    all_locations: bool = True
    branch_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    # Left out = keep the current supplier.
    supplier_id: uuid.UUID | None = None
    is_active: bool = True
    # On receipts instead of the name, when the shop turned that on. Left out = as it is, like the
    # ones after it down to modifier_group_ids.
    alternate_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
    color: Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")] | None = None
    # variable: the cashier types it. per_unit: by weight or measure (needs a unit with decimals).
    price_type: PriceType = "fixed"
    # Off = not among the buttons.
    show_on_pos: bool = True
    # Off = sold for someone else, not in the sales figures.
    is_revenue: bool = True
    # Youngest buyer, when age restricted; null = the shop's age.
    minimum_age: int | None = Field(default=None, ge=16, le=99)
    # On = can't be sold at a location while none are left there.
    auto_availability: bool = False
    # Other categories it is also in.
    more_category_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    label_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    modifier_group_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    variants: list[VariantIn] = Field(min_length=1, max_length=MAX_VARIANTS)

    @field_validator("image", "thumbnail")
    @classmethod
    def _picture(cls, value: str | None) -> str | None:
        return _picture_url(value)

    @model_validator(mode="after")
    def _check(self) -> ProductIn:
        if self.image and len(self.image) > IMAGE_CHARS:
            raise ValueError("The picture is too big. Use one under 300 KB.")
        if self.thumbnail and len(self.thumbnail) > THUMB_CHARS:
            raise ValueError("The thumbnail is too big.")
        names = [n.lower() for n in self.option_names]
        if len(set(names)) != len(names):
            raise ValueError("Each option can be used once.")
        if not self.option_names and len(self.variants) != 1:
            raise ValueError("Add options (e.g. Flavor) to have more than one variant.")
        combos: set[tuple[str, ...]] = set()
        for variant in self.variants:
            if len(variant.option_values) != len(self.option_names):
                raise ValueError("Every variant needs a value for each option.")
            combo = tuple(v.lower() for v in variant.option_values)
            if combo in combos:
                raise ValueError(f"The variant {' / '.join(variant.option_values)} is listed twice.")
            combos.add(combo)
        skus = [v.sku.lower() for v in self.variants if v.sku]
        if len(set(skus)) != len(skus):
            raise ValueError("Two variants have the same SKU.")
        barcodes = [code.lower() for v in self.variants for code in v.barcodes()]
        if len(set(barcodes)) != len(barcodes):
            raise ValueError("The same barcode is used twice.")
        return self


class VariantOut(BaseModel):
    id: uuid.UUID
    option_values: list[str]
    name: str
    sku: str | None
    barcode: str | None
    price: Decimal
    # None for people who can't edit products (cashiers don't see what the shop paid).
    cost: Decimal | None
    volume_ml: Decimal | None
    reorder_point: Decimal | None
    supplier_code: str | None = None
    is_active: bool
    available: bool
    age_restricted: bool
    image: str | None
    thumbnail: str | None
    shelves: dict[uuid.UUID, str]
    stock: dict[uuid.UUID, Decimal]
    prices: dict[uuid.UUID, Decimal]
    packs: list[PackOut] = Field(default_factory=list)


class ProductOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    category_id: uuid.UUID | None
    brand_id: uuid.UUID | None
    unit_id: uuid.UUID | None
    image: str | None
    thumbnail: str | None
    option_names: list[str]
    age_restricted: bool
    track_stock: bool
    tax_ids: list[uuid.UUID] | None
    all_locations: bool
    branch_ids: list[uuid.UUID]
    supplier_id: uuid.UUID | None = None
    is_active: bool
    alternate_name: str | None
    color: str | None
    price_type: PriceType
    show_on_pos: bool
    is_revenue: bool
    minimum_age: int | None
    auto_availability: bool
    more_category_ids: list[uuid.UUID]
    label_ids: list[uuid.UUID]
    modifier_group_ids: list[uuid.UUID]
    variants: list[VariantOut]


class ProductRow(BaseModel):
    id: uuid.UUID
    name: str
    thumbnail: str | None
    category: str | None
    brand: str | None
    sku: str | None
    variants: int
    price_min: Decimal
    price_max: Decimal
    # What the shop pays. Only for products.edit, and None when no variant has a cost.
    cost_min: Decimal | None = None
    cost_max: Decimal | None = None
    # Sold at every location, or only at these.
    all_locations: bool = True
    branch_ids: list[uuid.UUID] = Field(default_factory=list)
    # Total on hand (at the chosen location, or everywhere). None when the product isn't tracked.
    stock: Decimal | None
    low_stock: bool
    age_restricted: bool
    is_active: bool
    variable_price: bool
    show_on_pos: bool
    minimum_age: int | None
    # Off when none of its variants can be sold now (set by hand).
    available: bool


class ProductPage(BaseModel):
    items: list[ProductRow]
    total: int
    page: int
    page_size: int


# no_price: a variant costs $0 (not for "price typed at the register"). no_barcode: a variant has none.
StockFilter = Literal["all", "low", "out", "unavailable", "no_price", "no_barcode"]


class ProductCounts(BaseModel):
    """How many products need something, among those the other filters show."""

    all: int
    low: int
    out: int
    no_price: int
    no_barcode: int


class ProductSales(BaseModel):
    product_id: uuid.UUID
    # In the last 30 days with today, less what came back.
    sold: Decimal
    # One number a day, oldest first; the last one is today (the shop's own days).
    daily: list[Decimal]
    # The same total for each variant that sold.
    variants: dict[uuid.UUID, Decimal]


class ProductMatch(BaseModel):
    """The filters of the product list: a bulk action then covers every product they show."""

    search: str | None = Field(default=None, max_length=100)
    category_id: uuid.UUID | None = None
    brand_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    status: Literal["active", "archived", "all"] = "active"
    stock: StockFilter = "all"
    label_id: uuid.UUID | None = None
    modifier_group_id: uuid.UUID | None = None


class BulkAction(BaseModel):
    # Send ids, or match for everything the list shows (not for delete).
    ids: list[uuid.UUID] = Field(default_factory=list, max_length=1000)
    match: ProductMatch | None = None
    action: Literal[
        "archive",
        "activate",
        "delete",
        "set_category",
        "set_brand",
        "age_on",
        "age_off",
        "set_price",
        "available",
        "unavailable",
        "show_on_pos",
        "hide_on_pos",
        "add_label",
        "remove_label",
        "add_modifier_group",
        "remove_modifier_group",
        "add_location",
        "remove_location",
    ]
    # The category, brand, label, modifier group or location (branch). For set_category / set_brand null clears it.
    value: uuid.UUID | None = None
    # For set_price: the new price of every variant.
    price: Money | None = None
    # For set_price: leave prices that are already set, fill only the $0 ones.
    only_unpriced: bool = False
    # For set_price: also put archived products back on sale.
    activate: bool = False

    @model_validator(mode="after")
    def _check(self) -> Self:
        if bool(self.ids) == (self.match is not None):
            raise ValueError("Pick the products first")
        if self.action == "delete" and self.match is not None:
            raise ValueError("Pick the products to delete one page at a time")
        if self.action == "set_price" and not self.price:
            raise ValueError("Type a price above $0")
        if self.action.startswith(("add_", "remove_")) and self.value is None:
            raise ValueError("Pick which one")
        return self


class BulkResult(BaseModel):
    changed: int
    # Left archived because a variant has no price ($0).
    unpriced: int = 0
    # For remove_location: still sold there, because it is their only location.
    only_location: int = 0


class VariantHit(BaseModel):
    """A sellable variant, for barcode scans and item pickers (labels, stock, later the POS)."""

    variant_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    variant_name: str
    sku: str | None
    barcode: str | None
    # Price at the chosen location (its price list, if it has one and the item is on it).
    price: Decimal
    # The item's own price.
    base_price: Decimal
    thumbnail: str | None
    unit: str | None
    allow_decimal: bool
    track_stock: bool
    # On hand at the chosen location (or everywhere); None when not tracked.
    stock: Decimal | None
    reorder_point: Decimal | None
    alternate_name: str | None = None
    # Its button: its own colour, or its category's.
    color: str | None = None
    # variable = ask the cashier for the price and send it with the line.
    price_type: PriceType = "fixed"
    show_on_pos: bool = True
    # Needs an ID check (the item, or this variant).
    age_restricted: bool = False
    # False = can't be sold here now (switched off, or none left and the item follows its stock).
    available: bool = True
    # Choices to offer when it is added to a sale.
    modifier_groups: list[ModifierPick] = Field(default_factory=list)
    # Its cartons and other barcodes.
    packs: list[PackOut] = Field(default_factory=list)
    # The one of `packs` whose barcode was searched for: add `pack.units` of the item instead of 1.
    # null = found by its own barcode, SKU or name.
    pack: PackOut | None = None


class ImportIn(BaseModel):
    csv: str = Field(min_length=1, max_length=5_000_000)
    # Starting stock in the file goes to this location (default: the first one).
    branch_id: uuid.UUID | None = None


class ImportResult(BaseModel):
    created: int
    updated: int
    errors: list[str]
