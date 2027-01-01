"""Item library to and from a CSV file (one row per variant), like Square's item import / export.

Import: a row whose SKU (or barcode) is already used updates that variant. Other rows with the same item
name become one new item; its Option columns make the variants. A name that already exists with no
options updates that item's price. An empty cell leaves things as they are. Several names in one cell
(more categories, labels, modifier groups) are split by ";". Stock columns ("Stock: <location>") set the count at that location.
"""

import csv
import io
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.csvsafe import SafeWriter, uncell
from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.billing.service import check_limit
from app.modules.business.models import Branch
from app.modules.catalog import packs, service
from app.modules.catalog.models import (
    Brand,
    Category,
    ItemLabel,
    ModifierGroup,
    Product,
    ProductCategory,
    ProductLabel,
    ProductModifierGroup,
    Unit,
    Variant,
)
from app.modules.catalog.schemas import COLOR, ImportResult, PackIn, PackOut, ProductIn, VariantIn
from app.modules.inventory.models import StockLevel
from app.modules.inventory.service import change_stock

MAX_ROWS = 5000
MAX_ERRORS = 50
HEADER = [
    "Item name",
    "Option 1 name",
    "Option 1 value",
    "Option 2 name",
    "Option 2 value",
    "Option 3 name",
    "Option 3 value",
    "SKU",
    "Barcode",
    "More barcodes",
    "Packs",
    "Price",
    "Cost",
    "Category",
    "Brand",
    "Unit",
    "Reorder point",
    "E-liquid ml",
    "Age restricted",
    "Track stock",
    "Active",
    "Alternate name",
    "More categories",
    "Labels",
    "Modifier groups",
    "Price type",
    "Show on POS",
    "Available",
    "Automatic availability",
    "Revenue",
    "Minimum age",
    "Colour",
]
STOCK_PREFIX = "Stock: "
YES = {"yes", "y", "true", "1", "on"}
NO = {"no", "n", "false", "0", "off"}
PRICE_TYPES = ("fixed", "variable", "per_unit")


def _plain(value: Decimal | None) -> str:
    if value is None:
        return ""
    return format(value.normalize(), "f")


async def _linked_names(
    session: AsyncSession, business_id: uuid.UUID, link: Any, column: Any, other: Any
) -> dict[uuid.UUID, list[str]]:
    found: dict[uuid.UUID, list[str]] = {}
    for product_id, name in await session.execute(
        select(link.product_id, other.name)
        .join(other, other.id == column)
        .where(other.business_id == business_id)
        .order_by(func.lower(other.name))
    ):
        found.setdefault(product_id, []).append(name)
    return found


async def export_csv(session: AsyncSession, user: User, *, show_cost: bool) -> str:
    bid = user.business_id
    branches = list(
        await session.scalars(
            select(Branch).where(Branch.business_id == bid, Branch.is_active).order_by(Branch.created_at)
        )
    )
    names = {
        model: dict(
            (await session.execute(select(model.id, model.name).where(model.business_id == bid))).all()
        )
        for model in (Category, Brand, Unit)
    }
    decimals = set(await session.scalars(select(Unit.id).where(Unit.business_id == bid, Unit.allow_decimal)))
    links = {
        link: await _linked_names(session, bid, link, column, other)
        for link, column, other in (
            (ProductCategory, ProductCategory.category_id, Category),
            (ProductLabel, ProductLabel.label_id, ItemLabel),
            (ProductModifierGroup, ProductModifierGroup.group_id, ModifierGroup),
        )
    }
    levels: dict[tuple[uuid.UUID, uuid.UUID], Decimal] = {
        (v, b): q
        for v, b, q in await session.execute(
            select(StockLevel.variant_id, StockLevel.branch_id, StockLevel.quantity).where(
                StockLevel.business_id == bid
            )
        )
    }
    boxes = await packs.of_business(session, bid)
    out = io.StringIO()
    writer = SafeWriter(out)
    header = list(HEADER) if show_cost else [h for h in HEADER if h != "Cost"]
    writer.writerow(header + [f"{STOCK_PREFIX}{b.name}" for b in branches])
    rows = await session.execute(
        select(Product, Variant)
        .join(Variant, Variant.product_id == Product.id)
        .where(Product.business_id == bid)
        .order_by(func.lower(Product.name), Product.id, Variant.sort_order)
    )
    for product, variant in rows:
        options: list[str] = []
        for i in range(3):
            option_names = list(product.option_names or [])
            values = list(variant.option_values or [])
            options += [option_names[i], values[i]] if i < len(option_names) and i < len(values) else ["", ""]
        line: list[Any] = [
            product.name,
            *options,
            variant.sku or "",
            variant.barcode or "",
            "; ".join(p.barcode for p in boxes.get(variant.id, []) if p.units == 1 and p.barcode),
            "; ".join(
                " = ".join(filter(None, [p.name, str(p.units), p.barcode]))
                for p in boxes.get(variant.id, [])
                if p.units > 1
            ),
            _plain(variant.price),
        ]
        if show_cost:
            line.append(_plain(variant.cost))
        line += [
            names[Category].get(product.category_id, "") if product.category_id else "",
            names[Brand].get(product.brand_id, "") if product.brand_id else "",
            names[Unit].get(product.unit_id, "") if product.unit_id else "",
            _plain(variant.reorder_point),
            _plain(variant.volume_ml),
            "yes" if product.age_restricted or variant.age_restricted else "no",
            "yes" if product.track_stock else "no",
            "yes" if product.is_active and variant.is_active else "no",
            product.alternate_name or "",
            *("; ".join(links[link].get(product.id, [])) for link in links),
            service.price_type(product, product.unit_id in decimals),
            "yes" if product.show_on_pos else "no",
            "yes" if variant.available else "no",
            "yes" if product.auto_availability else "no",
            "yes" if product.is_revenue else "no",
            product.minimum_age or "",
            product.color or "",
        ]
        line += [_plain(levels.get((variant.id, b.id))) if product.track_stock else "" for b in branches]
        writer.writerow(line)
    return out.getvalue()


def read_packs(row: dict[str, str]) -> list[PackIn]:
    """More barcodes: "0123; 0456". Packs: "Carton = 10 = 0789; Case = 60" (the barcode is optional)."""
    found = [
        PackIn(barcode=code) for part in row.get("More barcodes", "").split(";") if (code := part.strip())
    ]
    for part in row.get("Packs", "").split(";"):
        if not part.strip():
            continue
        name, units, code = ([p.strip() for p in part.split("=")] + ["", ""])[:3]
        if not units.isdigit() or int(units) < 2:
            raise ValueError(f'Packs: write "{name or "Carton"} = 10 = barcode"')
        found.append(PackIn(name=name, units=int(units), barcode=code or None))
    return found


def read_money(value: str, field: str) -> Decimal | None:
    value = value.replace("$", "").replace(",", "").strip()
    if not value:
        return None
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"{field} must be a number") from exc
    if not number.is_finite():
        raise ValueError(f"{field} must be a number")
    if number > 1_000_000:
        raise ValueError(f"{field} is too large")
    if number < 0:
        raise ValueError(f"{field} can't be negative")
    return number


def read_flag(value: str, default: bool, field: str) -> bool:
    value = value.strip().lower()
    if not value:
        return default
    if value in YES:
        return True
    if value in NO:
        return False
    raise ValueError(f"{field} must be yes or no")


class NameLookup:
    """Category / brand / unit / label by name; missing ones are made. Modifier groups must exist: a new
    one would have nothing to pick."""

    def __init__(self, session: AsyncSession, user: User) -> None:
        self.session, self.user = session, user
        self.cache: dict[tuple[type, str], uuid.UUID] = {}

    async def load(self) -> None:
        bid = self.user.business_id
        await service.ensure_default_units(self.session, bid)
        for model in (Category, Brand, Unit, ItemLabel, ModifierGroup):
            for row_id, name in await self.session.execute(
                select(model.id, model.name).where(model.business_id == bid)
            ):
                self.cache.setdefault((model, name.lower()), row_id)
        for row_id, short in await self.session.execute(
            select(Unit.id, Unit.abbreviation).where(Unit.business_id == bid)
        ):
            self.cache.setdefault((Unit, short.lower()), row_id)
        # "Each" in an older file is the shop's Piece, not a new unit.
        piece = next((r for n in service.PIECE_NAMES if (r := self.cache.get((Unit, n)))), None)
        if piece:
            for name in service.PIECE_NAMES:
                self.cache.setdefault((Unit, name), piece)

    async def get(self, model: type, name: str) -> uuid.UUID | None:
        name = name.strip()[:80]
        if not name:
            return None
        key = (model, name.lower())
        if key not in self.cache:
            row: Any
            if model is ModifierGroup:
                raise ValueError(f'There is no modifier group called "{name}"')
            if model is Unit:
                row = Unit(business_id=self.user.business_id, name=name[:40], abbreviation=name[:10])
            else:
                row = model(business_id=self.user.business_id, name=name)
            self.session.add(row)
            await self.session.flush()
            self.cache[key] = row.id
        return self.cache[key]

    async def many(self, model: type, cell: str) -> list[uuid.UUID]:
        found = [await self.get(model, name) for name in cell.split(";")]
        return list(dict.fromkeys(i for i in found if i))


async def _details(lookup: NameLookup, row: dict[str, str]) -> dict[str, Any]:
    """How the item is sold and shown, as ProductIn fields; only the cells that are filled in."""
    found: dict[str, Any] = {}
    if row.get("Alternate name"):
        found["alternate_name"] = row["Alternate name"][:200]
    for column, attr, model in (
        ("More categories", "more_category_ids", Category),
        ("Labels", "label_ids", ItemLabel),
        ("Modifier groups", "modifier_group_ids", ModifierGroup),
    ):
        if row.get(column):
            found[attr] = await lookup.many(model, row[column])
    if row.get("Price type"):
        kind = row["Price type"].lower().replace(" ", "_")
        if kind not in PRICE_TYPES:
            raise ValueError("Price type must be fixed, variable or per_unit")
        found["price_type"] = kind
    for column, attr in (
        ("Show on POS", "show_on_pos"),
        ("Automatic availability", "auto_availability"),
        ("Revenue", "is_revenue"),
    ):
        if row.get(column):
            found[attr] = read_flag(row[column], True, column)
    if row.get("Minimum age"):
        if not row["Minimum age"].isdigit() or not 16 <= int(row["Minimum age"]) <= 99:
            raise ValueError("Minimum age must be 16 to 99")
        found["minimum_age"] = int(row["Minimum age"])
    if row.get("Colour"):
        if not COLOR.match(row["Colour"]):
            raise ValueError("Colour must look like #3056D3")
        found["color"] = row["Colour"].upper()
    return found


async def _change_details(session: AsyncSession, product: Product, details: dict[str, Any]) -> None:
    for attr, link, column in (
        ("more_category_ids", ProductCategory, "category_id"),
        ("label_ids", ProductLabel, "label_id"),
        ("modifier_group_ids", ProductModifierGroup, "group_id"),
    ):
        if attr in details:
            await session.execute(delete(link).where(link.product_id == product.id))
            session.add_all(
                link(product_id=product.id, **{column: i})
                for i in details.pop(attr)
                if attr != "more_category_ids" or i != product.category_id
            )
    if "price_type" in details:
        product.variable_price = details.pop("price_type") == "variable"
    for attr, value in details.items():
        setattr(product, attr, value)


async def import_csv(
    session: AsyncSession, user: User, text: str, branch_id: uuid.UUID | None
) -> ImportResult:
    bid = user.business_id
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    fields = [f.strip() for f in reader.fieldnames or []]
    if "Item name" not in fields or "Price" not in fields:
        raise AppError(422, "bad_file", "The file needs at least the columns Item name and Price.")
    branches = {
        b.name.lower(): b.id
        for b in await session.scalars(select(Branch).where(Branch.business_id == bid, Branch.is_active))
    }
    stock_columns: dict[str, uuid.UUID] = {}
    for field in fields:
        if field.startswith(STOCK_PREFIX):
            where = field.removeprefix(STOCK_PREFIX).strip().lower()
            if where not in branches:
                raise AppError(
                    422, "bad_file", f'There is no location called "{field.removeprefix(STOCK_PREFIX)}".'
                )
            stock_columns[field] = branches[where]
    if "Stock" in fields:
        if branch_id is None:
            first_branch = await session.scalar(
                select(Branch.id)
                .where(Branch.business_id == bid, Branch.is_active)
                .order_by(Branch.created_at)
                .limit(1)
            )
            if first_branch is None:
                raise AppError(409, "no_location", "Add a location first.")
            branch_id = first_branch
        elif branch_id not in branches.values():
            raise AppError(404, "not_found", "Location not found.")
        stock_columns["Stock"] = branch_id

    try:
        rows = [{(k or "").strip(): uncell((v or "").strip()) for k, v in row.items()} for row in reader]
    except csv.Error as exc:
        raise AppError(422, "bad_file", "This file can't be read as CSV.") from exc
    if not rows:
        raise AppError(422, "bad_file", "The file has no items.")
    if len(rows) > MAX_ROWS:
        raise AppError(422, "too_many_rows", f"Import up to {MAX_ROWS} rows at a time.")

    lookup = NameLookup(session, user)
    await lookup.load()
    by_code: dict[str, Variant] = {}
    for variant in await session.scalars(select(Variant).where(Variant.business_id == bid)):
        for code in (variant.sku, variant.barcode):
            if code:
                by_code.setdefault(code.lower(), variant)
    of_packs = await packs.of_business(session, bid)
    # Barcodes on packs, with the variant they belong to.
    pack_codes = {p.barcode.lower(): v for v, found in of_packs.items() for p in found if p.barcode}
    products = {
        p.name.lower(): p for p in await session.scalars(select(Product).where(Product.business_id == bid))
    }

    errors: list[str] = []
    updated = 0
    new_items: dict[str, list[tuple[int, dict[str, str]]]] = {}

    def fail(line: int, message: str) -> None:
        if len(errors) < MAX_ERRORS:
            errors.append(f"Row {line}: {message}")

    async def set_packs(variant: Variant, row: dict[str, str]) -> None:
        """A column that is empty or missing leaves its part as it is."""
        old = of_packs.get(variant.id, [])
        new = read_packs(row)
        if not new:
            return
        if not row.get("More barcodes"):
            new = [PackIn(barcode=p.barcode) for p in old if p.units == 1] + new
        if not row.get("Packs"):
            new += [PackIn(name=p.name, units=p.units, barcode=p.barcode) for p in old if p.units > 1]
        codes = [p.barcode.lower() for p in new if p.barcode]
        for code in codes:
            owner = by_code.get(code)
            if (
                codes.count(code) > 1
                or pack_codes.get(code, variant.id) != variant.id
                or (owner is not None and code in {(owner.barcode or "").lower()})
            ):
                raise ValueError(f"Barcode {code} is already used")
        await packs.clear(session, {variant.id})
        packs.add(session, bid, variant.id, new)
        await session.flush()
        for code in [c for c, v in pack_codes.items() if v == variant.id]:
            del pack_codes[code]
        pack_codes.update(dict.fromkeys(codes, variant.id))
        of_packs[variant.id] = [PackOut(**p.model_dump()) for p in new]

    async def set_stock(variant: Variant, row: dict[str, str]) -> None:
        for column, where in stock_columns.items():
            amount = read_money(row.get(column, ""), column)
            if amount is None:
                continue
            level = await session.get(StockLevel, (variant.id, where))
            if level is not None and Decimal(level.quantity) == amount:
                continue
            await change_stock(
                session,
                business_id=bid,
                variant_id=variant.id,
                branch_id=where,
                reason="import",
                set_to=amount,
                user_id=user.id,
            )

    for number, row in enumerate(rows, start=2):
        name = row.get("Item name", "")
        if not name:
            fail(number, "Item name is empty")
            continue
        try:
            sku = row.get("SKU", "").lower()
            barcode = row.get("Barcode", "").lower()
            match = by_code.get(sku) if sku else None
            match = match or (by_code.get(barcode) if barcode else None)
            if match is None and barcode in pack_codes:
                match = await session.get(Variant, pack_codes[barcode])
            existing = products.get(name.lower())
            if match is None and existing is not None and not existing.option_names and not sku:
                match = await session.scalar(
                    select(Variant).where(Variant.product_id == existing.id).limit(1)
                )
            if match is None:
                new_items.setdefault(name.lower(), []).append((number, row))
                continue
            details = await _details(lookup, row)
            available = read_flag(row.get("Available", ""), match.available, "Available")
            price = read_money(row.get("Price", ""), "Price")
            if price is not None:
                match.price = price
            match.available = available
            for column, attr in (
                ("Cost", "cost"),
                ("Reorder point", "reorder_point"),
                ("E-liquid ml", "volume_ml"),
            ):
                if column in row:
                    setattr(match, attr, read_money(row[column], column))
            if row.get("Barcode") and barcode not in pack_codes:
                match.barcode = row["Barcode"][:40]
            await set_packs(match, row)
            product = await session.get(Product, match.product_id)
            if product is not None:
                if row.get("Category"):
                    product.category_id = await lookup.get(Category, row["Category"])
                if row.get("Brand"):
                    product.brand_id = await lookup.get(Brand, row["Brand"])
                await _change_details(session, product, details)
                if product.track_stock:
                    await set_stock(match, row)
            updated += 1
        except ValueError as exc:
            fail(number, str(exc))

    created = 0
    if new_items:
        await check_limit(session, bid, "products", adding=len(new_items))
    for rows_of_item in new_items.values():
        first_line, first = rows_of_item[0]
        try:
            option_names = [first.get(f"Option {i} name", "") for i in (1, 2, 3)]
            option_names = [n for n in option_names if n]
            variants = []
            for _, row in rows_of_item:
                values = [row.get(f"Option {i} value", "") for i in range(1, len(option_names) + 1)]
                price = read_money(row.get("Price", ""), "Price")
                if price is None:
                    raise ValueError("Price is empty")
                variants.append(
                    VariantIn(
                        option_values=values,
                        sku=row.get("SKU") or None,
                        barcode=row.get("Barcode") or None,
                        packs=read_packs(row),
                        price=price,
                        cost=read_money(row.get("Cost", ""), "Cost"),
                        reorder_point=read_money(row.get("Reorder point", ""), "Reorder point"),
                        volume_ml=read_money(row.get("E-liquid ml", ""), "E-liquid ml"),
                        available=read_flag(row.get("Available", ""), True, "Available"),
                        age_restricted=read_flag(row.get("Age restricted", ""), True, "Age restricted"),
                        stock={
                            where: amount
                            for column, where in stock_columns.items()
                            if (amount := read_money(row.get(column, ""), column)) is not None
                        },
                    )
                )
            data = ProductIn(
                name=first["Item name"],
                option_names=option_names,
                category_id=await lookup.get(Category, first.get("Category", "")),
                brand_id=await lookup.get(Brand, first.get("Brand", "")),
                unit_id=await lookup.get(Unit, first.get("Unit", "")),
                # Some rows yes and some no: only those variants need the ID check.
                age_restricted=all(v.age_restricted for v in variants),
                track_stock=read_flag(first.get("Track stock", ""), True, "Track stock"),
                is_active=read_flag(first.get("Active", ""), True, "Active"),
                variants=variants,
                **await _details(lookup, first),
            )
            await service.add_product(session, user, data)
            created += 1
        except ValidationError as exc:
            message = str(exc.errors()[0]["msg"]).removeprefix("Value error, ")
            fail(first_line, message)
        except (ValueError, AppError) as exc:
            fail(first_line, exc.message if isinstance(exc, AppError) else str(exc))
    await session.commit()
    return ImportResult(created=created, updated=updated, errors=errors)
