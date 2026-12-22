"""Item library to and from a CSV file (one row per variant), like Square's item import / export.

Import: a row whose SKU (or barcode) is already used updates that variant. Other rows with the same item
name become one new item; its Option columns make the variants. A name that already exists with no
options updates that item's price. Stock columns ("Stock: <location>") set the count at that location.
"""

import csv
import io
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.csvsafe import SafeWriter, uncell
from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.billing.service import check_limit
from app.modules.business.models import Branch
from app.modules.catalog import service
from app.modules.catalog.models import Brand, Category, Product, Unit, Variant
from app.modules.catalog.schemas import ImportResult, ProductIn, VariantIn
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
]
STOCK_PREFIX = "Stock: "
YES = {"yes", "y", "true", "1", "on"}
NO = {"no", "n", "false", "0", "off"}


def _plain(value: Decimal | None) -> str:
    if value is None:
        return ""
    return format(value.normalize(), "f")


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
    levels: dict[tuple[uuid.UUID, uuid.UUID], Decimal] = {
        (v, b): q
        for v, b, q in await session.execute(
            select(StockLevel.variant_id, StockLevel.branch_id, StockLevel.quantity).where(
                StockLevel.business_id == bid
            )
        )
    }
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
            "yes" if product.age_restricted else "no",
            "yes" if product.track_stock else "no",
            "yes" if product.is_active and variant.is_active else "no",
        ]
        line += [_plain(levels.get((variant.id, b.id))) if product.track_stock else "" for b in branches]
        writer.writerow(line)
    return out.getvalue()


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
    """Category / brand / unit by name; missing ones are made."""

    def __init__(self, session: AsyncSession, user: User) -> None:
        self.session, self.user = session, user
        self.cache: dict[tuple[type, str], uuid.UUID] = {}

    async def load(self) -> None:
        bid = self.user.business_id
        await service.ensure_default_units(self.session, bid)
        for model in (Category, Brand, Unit):
            for row_id, name in await self.session.execute(
                select(model.id, model.name).where(model.business_id == bid)
            ):
                self.cache.setdefault((model, name.lower()), row_id)
        for row_id, short in await self.session.execute(
            select(Unit.id, Unit.abbreviation).where(Unit.business_id == bid)
        ):
            self.cache.setdefault((Unit, short.lower()), row_id)

    async def get(self, model: type, name: str) -> uuid.UUID | None:
        name = name.strip()[:80]
        if not name:
            return None
        key = (model, name.lower())
        if key not in self.cache:
            row: Any
            if model is Unit:
                row = Unit(business_id=self.user.business_id, name=name[:40], abbreviation=name[:10])
            else:
                row = model(business_id=self.user.business_id, name=name)
            self.session.add(row)
            await self.session.flush()
            self.cache[key] = row.id
        return self.cache[key]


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
    products = {
        p.name.lower(): p for p in await session.scalars(select(Product).where(Product.business_id == bid))
    }

    errors: list[str] = []
    updated = 0
    new_items: dict[str, list[tuple[int, dict[str, str]]]] = {}

    def fail(line: int, message: str) -> None:
        if len(errors) < MAX_ERRORS:
            errors.append(f"Row {line}: {message}")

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
            existing = products.get(name.lower())
            if match is None and existing is not None and not existing.option_names and not sku:
                match = await session.scalar(
                    select(Variant).where(Variant.product_id == existing.id).limit(1)
                )
            if match is None:
                new_items.setdefault(name.lower(), []).append((number, row))
                continue
            price = read_money(row.get("Price", ""), "Price")
            if price is not None:
                match.price = price
            for column, attr in (
                ("Cost", "cost"),
                ("Reorder point", "reorder_point"),
                ("E-liquid ml", "volume_ml"),
            ):
                if column in row:
                    setattr(match, attr, read_money(row[column], column))
            if row.get("Barcode"):
                match.barcode = row["Barcode"][:40]
            product = await session.get(Product, match.product_id)
            if product is not None:
                if row.get("Category"):
                    product.category_id = await lookup.get(Category, row["Category"])
                if row.get("Brand"):
                    product.brand_id = await lookup.get(Brand, row["Brand"])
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
                        price=price,
                        cost=read_money(row.get("Cost", ""), "Cost"),
                        reorder_point=read_money(row.get("Reorder point", ""), "Reorder point"),
                        volume_ml=read_money(row.get("E-liquid ml", ""), "E-liquid ml"),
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
                age_restricted=read_flag(first.get("Age restricted", ""), True, "Age restricted"),
                track_stock=read_flag(first.get("Track stock", ""), True, "Track stock"),
                is_active=read_flag(first.get("Active", ""), True, "Active"),
                variants=variants,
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
