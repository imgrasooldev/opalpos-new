"""The item library: products and their variants, categories, brands, units, options and price lists.

Like Square / Clover: every product has at least one variant (a product with no options has one variant
with no option values). Price, cost, SKU, barcode and stock belong to the variant.
"""

import uuid
from decimal import Decimal

from sqlalchemy import JSON, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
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


class Brand(IdMixin, TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "brands"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    note: Mapped[str | None] = mapped_column(String(255))


class Unit(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """How a product is counted and sold: each, ml, g, oz..."""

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
