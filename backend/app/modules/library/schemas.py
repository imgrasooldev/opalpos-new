import uuid
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.catalog.schemas import Money, ProductIn, VariantIn

Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]


class LibraryVariantIn(VariantIn):
    price: Money | None = None  # type: ignore[assignment]


class LibraryProductIn(ProductIn):
    """The same checks as a shop's product; category, brand and unit are names."""

    category: Short | None = None
    brand: Short | None = None
    unit: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    variants: list[LibraryVariantIn] = Field(min_length=1, max_length=250)  # type: ignore[assignment]


class LibraryVariantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    option_values: list[str]
    sku: str | None
    barcode: str | None
    price: Decimal | None
    volume_ml: Decimal | None


class LibraryRow(BaseModel):
    id: uuid.UUID
    name: str
    category: str | None
    brand: str | None
    thumbnail: str | None
    is_active: bool
    age_restricted: bool
    variants: int
    # The first few option values or the barcode, to tell products apart in the list.
    detail: str
    price_min: Decimal | None
    price_max: Decimal | None
    # Shops only: this shop already has it.
    added: bool = False
    # Admins only: how many shops took it.
    shops: int = 0


class LibraryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    category: str | None
    brand: str | None
    unit: str | None
    image: str | None
    thumbnail: str | None
    option_names: list[str]
    age_restricted: bool
    track_stock: bool
    is_active: bool
    variants: list[LibraryVariantOut] = []


class LibraryFilters(BaseModel):
    categories: list[str]
    brands: list[str]
    total: int


class LibraryImport(BaseModel):
    csv: str = Field(min_length=1, max_length=5_000_000)


class LibraryDelete(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=1000)


class Pick(BaseModel):
    id: uuid.UUID
    # The shop's own price for every variant; empty = the suggested prices.
    price: Money | None = None


class AddFromLibrary(BaseModel):
    items: list[Pick] = Field(min_length=1, max_length=200)


class Added(BaseModel):
    added: int
    errors: list[str]
