"""The product library: admins fill it, shops copy from it."""

import csv
import io
import uuid
from collections.abc import Sequence
from typing import Any

from pydantic import ValidationError
from sqlalchemy import Select, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.csvsafe import uncell
from app.core.errors import AppError
from app.core.sorting import ListPage, apply_sort, page_of, search_filter
from app.modules.auth.models import User
from app.modules.billing.service import check_limit
from app.modules.catalog import service as catalog
from app.modules.catalog.models import Brand, Category, Product, Unit, Variant
from app.modules.catalog.schemas import ImportResult, ProductIn, VariantIn
from app.modules.catalog.transfer import MAX_ERRORS, MAX_ROWS, NameLookup, read_flag, read_money
from app.modules.library.models import LibraryProduct, LibraryVariant
from app.modules.library.schemas import (
    Added,
    AddFromLibrary,
    LibraryFilters,
    LibraryOut,
    LibraryProductIn,
    LibraryRow,
    LibraryVariantIn,
    LibraryVariantOut,
)


async def _variants(session: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[LibraryVariant]]:
    found: dict[uuid.UUID, list[LibraryVariant]] = {}
    for variant in await session.scalars(
        select(LibraryVariant).where(LibraryVariant.product_id.in_(ids)).order_by(LibraryVariant.sort_order)
    ):
        found.setdefault(variant.product_id, []).append(variant)
    return found


async def filters(session: AsyncSession, *, only_active: bool) -> LibraryFilters:
    async def names(column: Any) -> list[str]:
        query = select(column).distinct().where(column.is_not(None))
        if only_active:
            query = query.where(LibraryProduct.is_active)
        return sorted(await session.scalars(query), key=str.lower)

    count = select(func.count(LibraryProduct.id))
    if only_active:
        count = count.where(LibraryProduct.is_active)
    return LibraryFilters(
        categories=await names(LibraryProduct.category),
        brands=await names(LibraryProduct.brand),
        total=await session.scalar(count) or 0,
    )


def _query(q: str | None, category: str | None, brand: str | None) -> Select[Any]:
    query = select(LibraryProduct)
    words = search_filter(q, LibraryProduct.name, LibraryProduct.brand, LibraryProduct.category)
    if words is not None and q:
        # A scanned barcode or a SKU finds its product too.
        code = q.strip().lower()
        coded = select(LibraryVariant.product_id).where(
            or_(func.lower(LibraryVariant.barcode) == code, func.lower(LibraryVariant.sku) == code)
        )
        query = query.where(or_(words, LibraryProduct.id.in_(coded)))
    if category:
        query = query.where(LibraryProduct.category == category)
    if brand:
        query = query.where(LibraryProduct.brand == brand)
    return query


def _row(product: LibraryProduct, variants: list[LibraryVariant]) -> LibraryRow:
    prices = [v.price for v in variants if v.price is not None]
    if product.option_names:
        names = [" / ".join(v.option_values) for v in variants[:3]]
        more = len(variants) - 3
        detail = ", ".join(names) + (f" +{more} more" if more > 0 else "")
    else:
        detail = (variants[0].barcode or variants[0].sku or "") if variants else ""
    return LibraryRow(
        id=product.id,
        name=product.name,
        category=product.category,
        brand=product.brand,
        thumbnail=product.thumbnail,
        is_active=product.is_active,
        age_restricted=product.age_restricted,
        variants=len(variants),
        detail=detail,
        price_min=min(prices, default=None),
        price_max=max(prices, default=None),
    )


async def list_library(
    session: AsyncSession,
    *,
    q: str | None,
    category: str | None,
    brand: str | None,
    sort: str | None,
    page: int,
    page_size: int,
    shop: uuid.UUID | None = None,
    hide_added: bool = False,
) -> ListPage[LibraryRow]:
    """shop: only what shops may see, with what this shop already has marked (or hidden)."""
    query = _query(q, category, brand)
    if shop is not None:
        query = query.where(LibraryProduct.is_active)
        if hide_added:
            query = query.where(LibraryProduct.id.not_in(_added(shop)))
    query = apply_sort(
        query,
        sort,
        {
            "name": func.lower(LibraryProduct.name),
            "category": LibraryProduct.category,
            "brand": LibraryProduct.brand,
            "created": LibraryProduct.created_at,
        },
        "name",
        LibraryProduct.id,
    )
    products, total = await page_of(session, query, page, page_size)
    ids = [p.id for p in products]
    variants = await _variants(session, ids)
    rows = [_row(p, variants.get(p.id, [])) for p in products]
    if shop is not None:
        mine = set(await session.scalars(_added(shop).where(LibraryVariant.product_id.in_(ids))))
        for row in rows:
            row.added = row.id in mine
    elif ids:
        taken = select(Product.library_id, func.count(distinct(Product.business_id))).where(
            Product.library_id.in_(ids), Product.admin_temp_until.is_(None)
        )
        counts = {k: n for k, n in await session.execute(taken.group_by(Product.library_id))}
        for row in rows:
            row.shops = counts.get(row.id, 0)
    return ListPage(items=rows, total=total, page=page, page_size=page_size)


def _added(shop: uuid.UUID) -> Select[uuid.UUID]:
    """Library products this shop has: copied from here, or one of its products has the same barcode."""
    copied = select(Product.library_id).where(Product.business_id == shop, Product.library_id.is_not(None))
    codes = select(Variant.barcode).where(Variant.business_id == shop, Variant.barcode.is_not(None))
    return select(LibraryVariant.product_id).where(
        or_(LibraryVariant.product_id.in_(copied), LibraryVariant.barcode.in_(codes))
    )


# ---------- Admin ----------


async def _get(session: AsyncSession, product_id: uuid.UUID) -> LibraryProduct:
    product = await session.get(LibraryProduct, product_id)
    if product is None:
        raise AppError(404, "not_found", "Product not found.")
    return product


async def get_product(session: AsyncSession, product_id: uuid.UUID) -> LibraryOut:
    product = await _get(session, product_id)
    out = LibraryOut.model_validate({**_fields(product), "variants": []})
    rows = (await _variants(session, [product.id])).get(product.id, [])
    out.variants = [LibraryVariantOut.model_validate(v) for v in rows]
    return out


def _fields(product: LibraryProduct) -> dict[str, Any]:
    return {name: getattr(product, name) for name in LibraryOut.model_fields if name != "variants"}


async def save_product(
    session: AsyncSession, data: LibraryProductIn, product_id: uuid.UUID | None = None
) -> LibraryProduct:
    """Not committed. Variants are matched by their option values, so ids stay when a price changes."""
    product = await _get(session, product_id) if product_id else LibraryProduct(name=data.name)
    same_name = select(LibraryProduct.id).where(func.lower(LibraryProduct.name) == data.name.lower())
    if product_id:
        same_name = same_name.where(LibraryProduct.id != product_id)
    if await session.scalar(same_name.limit(1)):
        raise AppError(409, "name_taken", f"{data.name} is already in the library.")
    codes = [v.barcode for v in data.variants if v.barcode]
    if codes:
        clash = select(LibraryVariant.barcode).where(LibraryVariant.barcode.in_(codes))
        if product_id:
            clash = clash.where(LibraryVariant.product_id != product_id)
        taken = await session.scalar(clash.limit(1))
        if taken:
            raise AppError(409, "barcode_taken", f"Barcode {taken} is already on another library product.")
    product.name = data.name
    product.description = data.description or None
    product.category = data.category or None
    product.brand = data.brand or None
    product.unit = data.unit or None
    product.image = data.image
    product.thumbnail = data.thumbnail if data.image else None
    product.option_names = list(data.option_names)
    product.age_restricted = data.age_restricted
    product.track_stock = data.track_stock
    product.is_active = data.is_active
    session.add(product)
    await session.flush()
    old = {
        tuple(x.lower() for x in v.option_values): v
        for v in (await _variants(session, [product.id])).get(product.id, [])
    }
    keep = {tuple(x.lower() for x in v.option_values) for v in data.variants}
    for key, gone in old.items():
        if key not in keep:
            await session.delete(gone)
    for kept in old.values():
        kept.barcode = None  # two variants may swap barcodes
    await session.flush()
    for position, item in enumerate(data.variants):
        row = old.get(tuple(x.lower() for x in item.option_values)) or LibraryVariant(product_id=product.id)
        row.option_values = list(item.option_values)
        row.sku, row.barcode = item.sku, item.barcode
        row.price, row.volume_ml = item.price, item.volume_ml
        row.sort_order = position
        session.add(row)
    await session.flush()
    return product


async def delete_products(session: AsyncSession, ids: Sequence[uuid.UUID]) -> int:
    """Shops that copied them keep their copies. Not committed."""
    rows = list(await session.scalars(select(LibraryProduct).where(LibraryProduct.id.in_(ids))))
    for row in rows:
        await session.delete(row)
    return len(rows)


async def import_csv(session: AsyncSession, text: str) -> ImportResult:
    """The same columns as a shop's product file (stock and cost are ignored), so a shop's export works
    too. A name already in the library is updated: its variants in the file change, the others stay."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    if "Item name" not in [(f or "").strip() for f in reader.fieldnames or []]:
        raise AppError(422, "bad_file", "The file needs at least the column Item name.")
    try:
        rows = [{(k or "").strip(): uncell((v or "").strip()) for k, v in row.items()} for row in reader]
    except (csv.Error, AttributeError) as exc:
        raise AppError(422, "bad_file", "This file can't be read as CSV.") from exc
    if not rows:
        raise AppError(422, "bad_file", "The file has no items.")
    if len(rows) > MAX_ROWS:
        raise AppError(422, "too_many_rows", f"Import up to {MAX_ROWS} rows at a time.")

    known = {p.name.lower(): p for p in await session.scalars(select(LibraryProduct))}
    groups: dict[str, list[tuple[int, dict[str, str]]]] = {}
    errors: list[str] = []
    for number, row in enumerate(rows, start=2):
        if row.get("Item name"):
            groups.setdefault(row["Item name"].lower(), []).append((number, row))
        else:
            errors.append(f"Row {number}: Item name is empty")
    created = updated = 0
    for key, lines in groups.items():
        line, first = lines[0]
        old = known.get(key)
        try:
            data = _from_rows([row for _, row in lines], old)
            if old is not None:
                present = {tuple(x.lower() for x in v.option_values) for v in data.variants}
                if old.option_names and [n.lower() for n in old.option_names] != [
                    n.lower() for n in data.option_names
                ]:
                    raise ValueError(f"{old.name} has the options {', '.join(old.option_names)}")
                if old.option_names:
                    for v in (await _variants(session, [old.id])).get(old.id, []):
                        if tuple(x.lower() for x in v.option_values) not in present:
                            data.variants.append(_keep(v))
            async with session.begin_nested():
                await save_product(session, data, old.id if old else None)
            if old is None:
                created += 1
            else:
                updated += 1
        except ValidationError as exc:
            errors.append(f"Row {line}: {str(exc.errors()[0]['msg']).removeprefix('Value error, ')}")
        except AppError as exc:
            errors.append(f"Row {line}: {exc.message}")
        except ValueError as exc:
            errors.append(f"Row {line}: {exc}")
    return ImportResult(created=created, updated=updated, errors=errors[:MAX_ERRORS])


def _keep(variant: LibraryVariant) -> LibraryVariantIn:
    return LibraryVariantIn(
        option_values=variant.option_values,
        sku=variant.sku,
        barcode=variant.barcode,
        price=variant.price,
        volume_ml=variant.volume_ml,
    )


def _from_rows(rows: list[dict[str, str]], old: LibraryProduct | None) -> LibraryProductIn:
    first = rows[0]
    option_names = [n for i in (1, 2, 3) if (n := first.get(f"Option {i} name", ""))]
    return LibraryProductIn(
        name=first["Item name"],
        description=first.get("Description") or (old.description if old else None),
        category=first.get("Category") or (old.category if old else None),
        brand=first.get("Brand") or (old.brand if old else None),
        unit=first.get("Unit") or (old.unit if old else None),
        image=old.image if old else None,
        thumbnail=old.thumbnail if old else None,
        option_names=option_names,
        age_restricted=read_flag(
            first.get("Age restricted", ""), old.age_restricted if old else True, "Age restricted"
        ),
        track_stock=read_flag(first.get("Track stock", ""), old.track_stock if old else True, "Track stock"),
        is_active=old.is_active if old else True,
        variants=[
            LibraryVariantIn(
                option_values=[row.get(f"Option {i} value", "") for i in range(1, len(option_names) + 1)],
                sku=row.get("SKU") or None,
                barcode=row.get("Barcode") or None,
                price=read_money(row.get("Price", ""), "Price"),
                volume_ml=read_money(row.get("E-liquid ml", ""), "E-liquid ml"),
            )
            for row in rows
        ],
    )


# ---------- Shop ----------


async def add_to_shop(session: AsyncSession, user: User, data: AddFromLibrary) -> Added:
    """Copy the picked products into the shop. One that can't be added is skipped and named."""
    prices = {pick.id: pick.price for pick in data.items}
    products = {
        p.id: p
        for p in await session.scalars(
            select(LibraryProduct).where(LibraryProduct.id.in_(prices), LibraryProduct.is_active)
        )
    }
    have = set(
        await session.scalars(_added(user.business_id).where(LibraryVariant.product_id.in_(list(prices))))
    )
    wanted = [products[i] for i in prices if i in products and i not in have]
    errors = [f"{products[i].name}: already in your shop" for i in prices if i in products and i in have]
    if wanted:
        await check_limit(session, user.business_id, "products", adding=len(wanted))
    variants = await _variants(session, [p.id for p in wanted])
    skus = {
        sku.lower()
        for sku in await session.scalars(
            select(Variant.sku).where(Variant.business_id == user.business_id, Variant.sku.is_not(None))
        )
        if sku
    }
    lookup = NameLookup(session, user)
    await lookup.load()
    added = 0
    for product in wanted:
        own = prices[product.id]
        rows = variants.get(product.id, [])
        ready: list[VariantIn] = []
        for v in rows:
            price = own if own is not None else v.price
            if price is None:
                break
            # The shop may already use this SKU for something else; it can set its own later.
            sku = v.sku if v.sku and v.sku.lower() not in skus else None
            if sku:
                skus.add(sku.lower())
            ready.append(
                VariantIn(
                    option_values=v.option_values,
                    sku=sku,
                    barcode=v.barcode,
                    price=price,
                    volume_ml=v.volume_ml,
                )
            )
        if not ready or len(ready) != len(rows):
            errors.append(f"{product.name}: type a price first")
            continue
        try:
            copy = await catalog.add_product(
                session,
                user,
                ProductIn(
                    name=product.name,
                    description=product.description,
                    category_id=await lookup.get(Category, product.category or ""),
                    brand_id=await lookup.get(Brand, product.brand or ""),
                    unit_id=await lookup.get(Unit, product.unit or ""),
                    image=product.image,
                    thumbnail=product.thumbnail,
                    option_names=product.option_names,
                    age_restricted=product.age_restricted,
                    track_stock=product.track_stock,
                    variants=ready,
                ),
            )
        except AppError as exc:
            errors.append(f"{product.name}: {exc.message}")
            continue
        copy.library_id = product.id
        added += 1
    await session.commit()
    return Added(added=added, errors=errors[:MAX_ERRORS])
