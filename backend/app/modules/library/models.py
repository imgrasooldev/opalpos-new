"""The product library: smoke & vape products OpalPOS keeps ready for every shop.

A shop picks from it and gets its own copy (price, stock and edits are the shop's), so a change here
never touches a shop's products. Category, brand and unit are plain names: each shop has its own lists.
"""

import uuid
from decimal import Decimal

from sqlalchemy import JSON, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, IdMixin, TimestampMixin


class LibraryProduct(IdMixin, TimestampMixin, Base):
    __tablename__ = "library_products"

    name: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(80), index=True)
    brand: Mapped[str | None] = mapped_column(String(80), index=True)
    unit: Mapped[str | None] = mapped_column(String(40))
    image: Mapped[str | None] = mapped_column(Text)
    thumbnail: Mapped[str | None] = mapped_column(Text)
    option_names: Mapped[list[str]] = mapped_column(JSON, default=list)
    age_restricted: Mapped[bool] = mapped_column(default=True)
    track_stock: Mapped[bool] = mapped_column(default=True)
    # Off = shops don't see it (still being filled in, or no longer made).
    is_active: Mapped[bool] = mapped_column(default=True)


class LibraryVariant(IdMixin, Base):
    __tablename__ = "library_variants"

    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("library_products.id", ondelete="CASCADE"), index=True
    )
    option_values: Mapped[list[str]] = mapped_column(JSON, default=list)
    sku: Mapped[str | None] = mapped_column(String(40))
    barcode: Mapped[str | None] = mapped_column(String(40), unique=True)
    # Suggested retail price; the shop can change it before adding.
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    volume_ml: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    sort_order: Mapped[int] = mapped_column(default=0)
