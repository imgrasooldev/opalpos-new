"""The item library: products and their variants, categories, brands, units, options and price lists.

Like Square / Clover: every product has at least one variant (a product with no options has one variant
with no option values). Price, cost, SKU, barcode and stock belong to the variant.
"""

import uuid
from decimal import Decimal

from sqlalchemy import JSON, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin


class Category(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "categories"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    # One level of sub-categories, e.g. "E-liquids" > "Salt nic".
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    # Colour of the button on the POS, "#RRGGBB".
    color: Mapped[str | None] = mapped_column(String(7))
    # Place on the POS; the same number = by name.
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")


class Brand(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "brands"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    note: Mapped[str | None] = mapped_column(String(255))


class Unit(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """How a product is counted and sold: piece, ml, g, oz..."""

    __tablename__ = "units"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(40))
    abbreviation: Mapped[str] = mapped_column(String(10))
    # Off = whole numbers only (1, 2, 3); on = 1.5 g is allowed.
    allow_decimal: Mapped[bool] = mapped_column(default=False)


class ItemOption(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """A reusable option with its values, e.g. Flavor: Mango, Mint, Tobacco. Products pick from these."""

    __tablename__ = "item_options"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(40))
    values: Mapped[list[str]] = mapped_column(JSON, default=list)


class Product(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "products"
    __table_args__ = (Index("ix_products_business_name", "business_id", "name"),)

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    brand_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("brands.id", ondelete="SET NULL"), index=True
    )
    unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("units.id", ondelete="SET NULL"))
    # Data URLs made small in the browser: image up to 600 px, thumbnail 96 px for lists and the POS.
    image: Mapped[str | None] = mapped_column(Text)
    thumbnail: Mapped[str | None] = mapped_column(Text)
    # Names of the options its variants use, in order, e.g. ["Flavor", "Nicotine"]. Empty = one variant.
    option_names: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Needs an ID check at checkout (tobacco 21). On by default in a smoke & vape shop.
    age_restricted: Mapped[bool] = mapped_column(default=True)
    # Off for services and items you don't count (e.g. a coil install).
    track_stock: Mapped[bool] = mapped_column(default=True)
    # None = every tax the shop charges; a list = only these tax rate ids ([] = not taxed).
    tax_ids: Mapped[list[str] | None] = mapped_column(JSON)
    # On = sold at every location, also ones added later. Off = only the locations in product_branches.
    all_locations: Mapped[bool] = mapped_column(default=True)
    # Who it is usually bought from: reorders are grouped into one purchase order per supplier.
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("suppliers.id", ondelete="SET NULL"), index=True
    )
    is_active: Mapped[bool] = mapped_column(default=True)
    # Printed on receipts instead of the name, when the shop turned that on (Settings > Receipts).
    alternate_name: Mapped[str | None] = mapped_column(String(200))
    # Its button on the POS, "#RRGGBB"; None = its category's colour.
    color: Mapped[str | None] = mapped_column(String(7))
    # The cashier types the price at checkout.
    variable_price: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Off = not among the items on the POS (e.g. out of season); still counted and in lists.
    show_on_pos: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Off = sold for someone else (gift cards, donations): kept out of the sales figures.
    is_revenue: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Youngest buyer, when age restricted; None = the shop's age (Settings > ID check).
    minimum_age: Mapped[int | None] = mapped_column()
    # On = can't be sold at a location while none are left there.
    auto_availability: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Copied from this OpalPOS library product (app.modules.library).
    library_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("library_products.id", ondelete="SET NULL"), index=True
    )


class ProductBranch(Base):
    __tablename__ = "product_branches"

    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("branches.id", ondelete="CASCADE"), primary_key=True
    )


class Variant(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "product_variants"
    __table_args__ = (
        UniqueConstraint("business_id", "sku", name="uq_product_variants_sku"),
        UniqueConstraint("business_id", "barcode", name="uq_product_variants_barcode"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    # One value per product.option_names, same order, e.g. ["Mango", "5%"].
    option_values: Mapped[list[str]] = mapped_column(JSON, default=list)
    sku: Mapped[str | None] = mapped_column(String(40))
    # UPC / EAN printed on the box, or one OpalPOS made for in-store labels.
    barcode: Mapped[str | None] = mapped_column(String(40))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    # E-liquid in the bottle / pod, for per-ml excise tax.
    volume_ml: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    # Low stock alert at or below this many (per location).
    reorder_point: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    # The supplier's own code for it (shown on purchase orders).
    supplier_code: Mapped[str | None] = mapped_column(String(60))
    sort_order: Mapped[int] = mapped_column(default=0)
    is_active: Mapped[bool] = mapped_column(default=True)
    # Off = sold out or not to be sold for now; it stays on the POS, greyed out.
    available: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Needs an ID check of its own, when the item as a whole doesn't.
    age_restricted: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Its own picture instead of the item's: up to 320 px, and 96 px for the POS. Not read with every
    # variant: ask for these columns by name.
    image: Mapped[str | None] = mapped_column(Text, deferred=True)
    thumbnail: Mapped[str | None] = mapped_column(Text, deferred=True)


class VariantPack(IdMixin, AdminTempMixin, Base):
    """So many of one variant sold or bought together (a carton of 10), or just another barcode (1)."""

    __tablename__ = "variant_packs"
    __table_args__ = (UniqueConstraint("business_id", "barcode", name="uq_variant_packs_barcode"),)

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    variant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("product_variants.id", ondelete="CASCADE"), index=True
    )
    # e.g. "Carton"; none for another barcode.
    name: Mapped[str | None] = mapped_column(String(40))
    units: Mapped[int] = mapped_column(default=1, server_default="1")
    barcode: Mapped[str | None] = mapped_column(String(40))
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")


class ProductCategory(Base):
    """Other categories an item is also in. Its main one (for reports) is products.category_id."""

    __tablename__ = "product_categories"

    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class ItemLabel(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """A word to sort items by across categories, e.g. "Clearance" or "Staff pick"."""

    __tablename__ = "item_labels"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    # Has its own line in the sales report.
    show_in_reports: Mapped[bool] = mapped_column(default=False)


class SavedDiscount(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """A discount with a name the cashier picks, e.g. "Military 10%". Given by hand, not by itself."""

    __tablename__ = "saved_discounts"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(10))  # percent, amount
    value: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class ProductLabel(Base):
    __tablename__ = "product_labels"

    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    label_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("item_labels.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class ModifierGroup(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """Choices added to an item when it is sold, e.g. "Hookah extras": extra coal, ice hose."""

    __tablename__ = "modifier_groups"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    # How many must / may be picked from it; max None = any number.
    min_required: Mapped[int] = mapped_column(default=0)
    max_allowed: Mapped[int | None] = mapped_column()
    # Ask by itself when the item is added to a sale (always, when some are required).
    show_by_default: Mapped[bool] = mapped_column(default=True)
    sort_order: Mapped[int] = mapped_column(default=0)


class Modifier(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "modifiers"

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("modifier_groups.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    alternate_name: Mapped[str | None] = mapped_column(String(80))
    # Added to the item's price.
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))
    available: Mapped[bool] = mapped_column(default=True)
    sort_order: Mapped[int] = mapped_column(default=0)


class ProductModifierGroup(Base):
    __tablename__ = "product_modifier_groups"

    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("modifier_groups.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class PriceList(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """Other prices for the same items, e.g. Wholesale or Staff. Given to customers at checkout."""

    __tablename__ = "price_lists"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    description: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)


class PriceListPrice(Base):
    __tablename__ = "price_list_prices"

    price_list_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("price_lists.id", ondelete="CASCADE"), primary_key=True
    )
    variant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("product_variants.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
