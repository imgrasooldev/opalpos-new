"""The item library. Every query is limited to the user's business."""

import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import Select, String, Subquery, and_, case, cast, delete, func, or_, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.database import utcnow
from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.billing.service import check_limit
from app.modules.business.models import Branch
from app.modules.catalog import modifiers, packs, sold
from app.modules.catalog.models import (
    Brand,
    Category,
    ItemLabel,
    ItemOption,
    ModifierGroup,
    PriceList,
    PriceListPrice,
    Product,
    ProductBranch,
    ProductCategory,
    ProductLabel,
    ProductModifierGroup,
    SavedDiscount,
    Unit,
    Variant,
    VariantPack,
)
from app.modules.catalog.pricing import location_prices
from app.modules.catalog.schemas import (
    BrandIn,
    BrandOut,
    BulkAction,
    BulkResult,
    CategoryIn,
    CategoryOut,
    LabelIn,
    LabelOut,
    OptionIn,
    OptionOut,
    PriceListIn,
    PriceListOut,
    PriceType,
    ProductCounts,
    ProductIn,
    ProductOut,
    ProductPage,
    ProductRow,
    SavedDiscountIn,
    SavedDiscountOut,
    StockFilter,
    UnitIn,
    UnitOut,
    VariantHit,
    VariantOut,
)
from app.modules.customers.models import Customer, CustomerGroup
from app.modules.inventory.models import StockLevel
from app.modules.inventory.service import change_stock, variant_name
from app.modules.shop_settings.models import TaxRate

MAX_LIST_ROWS = 500  # categories, brands, units, options, price lists per shop
DEFAULT_UNITS = [
    ("Piece", "pcs", False),
    ("Milliliter", "ml", True),
    ("Gram", "g", True),
    ("Ounce", "oz", True),
]
# One thing, however a file or the library writes it.
PIECE_NAMES = ("piece", "pieces", "pcs", "pc", "each", "ea")

LABELS: dict[type, str] = {
    Category: "category",
    Brand: "brand",
    Unit: "unit",
    ItemOption: "option",
    PriceList: "selling price group",
    ItemLabel: "label",
    SavedDiscount: "discount",
}


async def _get[T: (Category, Brand, Unit, ItemOption, PriceList, ItemLabel, SavedDiscount)](
    session: AsyncSession, user: User, model: type[T], item_id: uuid.UUID
) -> T:
    row = await session.get(model, item_id)
    if row is None or row.business_id != user.business_id:
        raise AppError(404, "not_found", f"{LABELS[model].capitalize()} not found.")
    return row


async def _unique_name[T: (Category, Brand, Unit, ItemOption, PriceList, ItemLabel, SavedDiscount)](
    session: AsyncSession, user: User, model: type[T], name: str, skip: uuid.UUID | None, **same: Any
) -> None:
    query = select(model.id).where(
        model.business_id == user.business_id, func.lower(model.name) == name.lower()
    )
    for column, value in same.items():
        query = query.where(
            getattr(model, column).is_(None) if value is None else getattr(model, column) == value
        )
    if skip:
        query = query.where(model.id != skip)
    if await session.scalar(query):
        raise AppError(409, "name_taken", f"A {LABELS[model]} called {name} already exists.")


async def _room[T: (Category, Brand, Unit, ItemOption, PriceList, ItemLabel, SavedDiscount)](
    session: AsyncSession, user: User, model: type[T]
) -> None:
    count = await session.scalar(select(func.count(model.id)).where(model.business_id == user.business_id))
    if (count or 0) >= MAX_LIST_ROWS:
        raise AppError(409, "too_many", f"A shop can have up to {MAX_LIST_ROWS} {LABELS[model]}s.")


async def _product_counts(session: AsyncSession, user: User, column: Any) -> dict[uuid.UUID, int]:
    rows = await session.execute(
        select(column, func.count(Product.id))
        .where(Product.business_id == user.business_id, column.is_not(None))
        .group_by(column)
    )
    return {key: count for key, count in rows}


# ---------- Categories ----------


async def _category_counts(session: AsyncSession, user: User) -> dict[uuid.UUID, int]:
    """Items in each category, also those that have it as one of their other categories."""
    counts = await _product_counts(session, user, Product.category_id)
    for category_id, count in await session.execute(
        select(ProductCategory.category_id, func.count())
        .join(Category, Category.id == ProductCategory.category_id)
        .where(Category.business_id == user.business_id)
        .group_by(ProductCategory.category_id)
    ):
        counts[category_id] = counts.get(category_id, 0) + count
    return counts


def _category_out(row: Category, counts: dict[uuid.UUID, int]) -> CategoryOut:
    return CategoryOut(
        id=row.id,
        name=row.name,
        parent_id=row.parent_id,
        color=row.color,
        products=counts.get(row.id, 0),
        sort_order=row.sort_order,
    )


async def list_categories(session: AsyncSession, user: User) -> list[CategoryOut]:
    counts = await _category_counts(session, user)
    rows = await session.scalars(
        select(Category)
        .where(Category.business_id == user.business_id)
        .order_by(Category.sort_order, func.lower(Category.name))
    )
    return [_category_out(c, counts) for c in rows]


async def order_categories(session: AsyncSession, user: User, ids: list[uuid.UUID]) -> list[CategoryOut]:
    rows = {
        c.id: c
        for c in await session.scalars(select(Category).where(Category.business_id == user.business_id))
    }
    if set(ids) != set(rows) or len(ids) != len(rows):
        raise AppError(422, "bad_order", "Send every category once.")
    for place, category_id in enumerate(ids):
        rows[category_id].sort_order = place
    await session.commit()
    return await list_categories(session, user)


async def _check_parent(session: AsyncSession, user: User, data: CategoryIn, me: uuid.UUID | None) -> None:
    if data.parent_id is None:
        return
    parent = await _get(session, user, Category, data.parent_id)
    if parent.parent_id is not None:
        raise AppError(422, "too_deep", "A sub-category can't have its own sub-categories.")
    if me is not None:
        if parent.id == me:
            raise AppError(422, "own_parent", "A category can't be inside itself.")
        if await session.scalar(select(Category.id).where(Category.parent_id == me)):
            raise AppError(
                422, "too_deep", "This category has sub-categories, so it can't go inside another one."
            )


async def save_category(
    session: AsyncSession, user: User, data: CategoryIn, category_id: uuid.UUID | None = None
) -> CategoryOut:
    row = await _get(session, user, Category, category_id) if category_id else None
    await _check_parent(session, user, data, category_id)
    await _unique_name(session, user, Category, data.name, category_id, parent_id=data.parent_id)
    if row is None:
        await _room(session, user, Category)
        # After the others, once they have been put in order.
        last = await session.scalar(
            select(func.max(Category.sort_order)).where(Category.business_id == user.business_id)
        )
        row = Category(business_id=user.business_id, sort_order=last + 1 if last else 0)
        session.add(row)
    row.name, row.parent_id, row.color = data.name, data.parent_id, data.color
    await session.commit()
    return _category_out(row, await _category_counts(session, user))


# ---------- Brands ----------


async def list_brands(session: AsyncSession, user: User) -> list[BrandOut]:
    counts = await _product_counts(session, user, Product.brand_id)
    rows = await session.scalars(
        select(Brand).where(Brand.business_id == user.business_id).order_by(func.lower(Brand.name))
    )
    return [BrandOut(id=b.id, name=b.name, note=b.note, products=counts.get(b.id, 0)) for b in rows]


async def save_brand(
    session: AsyncSession, user: User, data: BrandIn, brand_id: uuid.UUID | None = None
) -> BrandOut:
    row = await _get(session, user, Brand, brand_id) if brand_id else None
    await _unique_name(session, user, Brand, data.name, brand_id)
    if row is None:
        await _room(session, user, Brand)
        row = Brand(business_id=user.business_id)
        session.add(row)
    row.name, row.note = data.name, data.note or None
    await session.commit()
    counts = await _product_counts(session, user, Product.brand_id)
    return BrandOut(id=row.id, name=row.name, note=row.note, products=counts.get(row.id, 0))


# ---------- Units ----------


async def ensure_default_units(session: AsyncSession, business_id: uuid.UUID) -> None:
    """A shop's first look at units gets Piece / ml / g / oz."""
    if await session.scalar(select(Unit.id).where(Unit.business_id == business_id).limit(1)):
        return
    session.add_all(
        Unit(business_id=business_id, name=name, abbreviation=short, allow_decimal=decimals)
        for name, short, decimals in DEFAULT_UNITS
    )
    await session.commit()


async def list_units(session: AsyncSession, user: User) -> list[UnitOut]:
    await ensure_default_units(session, user.business_id)
    counts = await _product_counts(session, user, Product.unit_id)
    rows = await session.scalars(
        select(Unit).where(Unit.business_id == user.business_id).order_by(Unit.created_at, Unit.id)
    )
    return [
        UnitOut(
            id=u.id,
            name=u.name,
            abbreviation=u.abbreviation,
            allow_decimal=u.allow_decimal,
            products=counts.get(u.id, 0),
        )
        for u in rows
    ]


async def save_unit(
    session: AsyncSession, user: User, data: UnitIn, unit_id: uuid.UUID | None = None
) -> UnitOut:
    row = await _get(session, user, Unit, unit_id) if unit_id else None
    await _unique_name(session, user, Unit, data.name, unit_id)
    if row is None:
        await _room(session, user, Unit)
        row = Unit(business_id=user.business_id)
        session.add(row)
    row.name, row.abbreviation, row.allow_decimal = data.name, data.abbreviation, data.allow_decimal
    await session.commit()
    counts = await _product_counts(session, user, Product.unit_id)
    return UnitOut(
        id=row.id,
        name=row.name,
        abbreviation=row.abbreviation,
        allow_decimal=row.allow_decimal,
        products=counts.get(row.id, 0),
    )


# ---------- Options ----------


async def list_options(session: AsyncSession, user: User) -> list[OptionOut]:
    rows = await session.scalars(
        select(ItemOption)
        .where(ItemOption.business_id == user.business_id)
        .order_by(func.lower(ItemOption.name))
    )
    return [OptionOut(id=o.id, name=o.name, values=list(o.values or [])) for o in rows]


async def save_option(
    session: AsyncSession, user: User, data: OptionIn, option_id: uuid.UUID | None = None
) -> OptionOut:
    row = await _get(session, user, ItemOption, option_id) if option_id else None
    await _unique_name(session, user, ItemOption, data.name, option_id)
    if row is None:
        await _room(session, user, ItemOption)
        row = ItemOption(business_id=user.business_id)
        session.add(row)
    row.name, row.values = data.name, list(data.values)
    await session.commit()
    return OptionOut(id=row.id, name=row.name, values=list(row.values))


# ---------- Labels ----------


async def _label_counts(session: AsyncSession, user: User) -> dict[uuid.UUID, int]:
    rows = await session.execute(
        select(ProductLabel.label_id, func.count())
        .join(ItemLabel, ItemLabel.id == ProductLabel.label_id)
        .where(ItemLabel.business_id == user.business_id)
        .group_by(ProductLabel.label_id)
    )
    return {label_id: count for label_id, count in rows}


def _label_out(row: ItemLabel, counts: dict[uuid.UUID, int]) -> LabelOut:
    return LabelOut(
        id=row.id, name=row.name, show_in_reports=row.show_in_reports, products=counts.get(row.id, 0)
    )


async def list_labels(session: AsyncSession, user: User) -> list[LabelOut]:
    counts = await _label_counts(session, user)
    rows = await session.scalars(
        select(ItemLabel)
        .where(ItemLabel.business_id == user.business_id)
        .order_by(func.lower(ItemLabel.name))
    )
    return [_label_out(row, counts) for row in rows]


async def save_label(
    session: AsyncSession, user: User, data: LabelIn, label_id: uuid.UUID | None = None
) -> LabelOut:
    row = await _get(session, user, ItemLabel, label_id) if label_id else None
    await _unique_name(session, user, ItemLabel, data.name, label_id)
    if row is None:
        await _room(session, user, ItemLabel)
        row = ItemLabel(business_id=user.business_id)
        session.add(row)
    row.name, row.show_in_reports = data.name, data.show_in_reports
    await session.commit()
    return _label_out(row, await _label_counts(session, user))


# ---------- Discounts the cashier picks ----------


async def list_discounts(session: AsyncSession, user: User) -> list[SavedDiscountOut]:
    rows = await session.scalars(
        select(SavedDiscount)
        .where(SavedDiscount.business_id == user.business_id)
        .order_by(func.lower(SavedDiscount.name))
    )
    return [SavedDiscountOut.model_validate(row, from_attributes=True) for row in rows]


async def save_discount(
    session: AsyncSession, user: User, data: SavedDiscountIn, discount_id: uuid.UUID | None = None
) -> SavedDiscountOut:
    row = await _get(session, user, SavedDiscount, discount_id) if discount_id else None
    await _unique_name(session, user, SavedDiscount, data.name, discount_id)
    if row is None:
        await _room(session, user, SavedDiscount)
        row = SavedDiscount(business_id=user.business_id)
        session.add(row)
    row.name, row.kind, row.value = data.name, data.kind, data.value
    await session.commit()
    await session.refresh(row)
    return SavedDiscountOut.model_validate(row, from_attributes=True)


# ---------- Price lists ----------


async def _price_list_counts(session: AsyncSession, user: User) -> dict[uuid.UUID, int]:
    rows = await session.execute(
        select(PriceListPrice.price_list_id, func.count())
        .join(PriceList, PriceList.id == PriceListPrice.price_list_id)
        .where(PriceList.business_id == user.business_id)
        .group_by(PriceListPrice.price_list_id)
    )
    return {key: count for key, count in rows}


async def _price_list_branches(
    session: AsyncSession, user: User
) -> dict[uuid.UUID, list[tuple[uuid.UUID, str]]]:
    rows = await session.execute(
        select(Branch.price_list_id, Branch.id, Branch.name)
        .where(Branch.business_id == user.business_id, Branch.price_list_id.is_not(None))
        .order_by(Branch.created_at)
    )
    found: dict[uuid.UUID, list[tuple[uuid.UUID, str]]] = {}
    for list_id, branch_id, name in rows:
        if list_id is not None:
            found.setdefault(list_id, []).append((branch_id, name))
    return found


async def list_price_lists(session: AsyncSession, user: User) -> list[PriceListOut]:
    counts = await _price_list_counts(session, user)
    where = await _price_list_branches(session, user)
    rows = await session.scalars(
        select(PriceList)
        .where(PriceList.business_id == user.business_id)
        .order_by(func.lower(PriceList.name))
    )
    return [
        PriceListOut(
            id=p.id,
            name=p.name,
            description=p.description,
            is_active=p.is_active,
            items=counts.get(p.id, 0),
            branch_ids=[b for b, _ in where.get(p.id, [])],
            locations=[n for _, n in where.get(p.id, [])],
        )
        for p in rows
    ]


async def get_price_list(
    session: AsyncSession, user: User, list_id: uuid.UUID, category_id: uuid.UUID | None
) -> PriceList:
    """The list to fill, once the category is known to be this shop's too."""
    if category_id:
        await _get(session, user, Category, category_id)
    return await _get(session, user, PriceList, list_id)


async def save_price_list(
    session: AsyncSession, user: User, data: PriceListIn, list_id: uuid.UUID | None = None
) -> PriceListOut:
    row = await _get(session, user, PriceList, list_id) if list_id else None
    await _unique_name(session, user, PriceList, data.name, list_id)
    if row is None:
        await _room(session, user, PriceList)
        row = PriceList(business_id=user.business_id)
        session.add(row)
    row.name, row.description, row.is_active = data.name, data.description or None, data.is_active
    await session.commit()
    counts = await _price_list_counts(session, user)
    where = await _price_list_branches(session, user)
    return PriceListOut(
        id=row.id,
        name=row.name,
        description=row.description,
        is_active=row.is_active,
        items=counts.get(row.id, 0),
        branch_ids=[b for b, _ in where.get(row.id, [])],
        locations=[n for _, n in where.get(row.id, [])],
    )


async def delete_row[T: (Category, Brand, Unit, ItemOption, PriceList, ItemLabel, SavedDiscount)](
    session: AsyncSession, user: User, model: type[T], item_id: uuid.UUID
) -> None:
    """Products keep working: their category / brand / unit is cleared; price list prices go with the list."""
    row = await _get(session, user, model, item_id)
    # Done here too (not only by the database), so it's the same on every database.
    if model is Category:
        await session.execute(update(Category).where(Category.parent_id == row.id).values(parent_id=None))
        await session.execute(update(Product).where(Product.category_id == row.id).values(category_id=None))
        await session.execute(delete(ProductCategory).where(ProductCategory.category_id == row.id))
    elif model is ItemLabel:
        await session.execute(delete(ProductLabel).where(ProductLabel.label_id == row.id))
    elif model is Brand:
        await session.execute(update(Product).where(Product.brand_id == row.id).values(brand_id=None))
    elif model is Unit:
        await session.execute(update(Product).where(Product.unit_id == row.id).values(unit_id=None))
    elif model is PriceList:
        await session.execute(update(Branch).where(Branch.price_list_id == row.id).values(price_list_id=None))
        for owner in (Customer, CustomerGroup):
            await session.execute(
                update(owner).where(owner.price_list_id == row.id).values(price_list_id=None)
            )
    await session.delete(row)
    await session.commit()


# ---------- Products ----------


async def _check_refs(
    session: AsyncSession, user: User, data: ProductIn, product_id: uuid.UUID | None
) -> None:
    if data.category_id:
        await _get(session, user, Category, data.category_id)
    if data.brand_id:
        await _get(session, user, Brand, data.brand_id)
    if data.unit_id:
        await _get(session, user, Unit, data.unit_id)
    if data.supplier_id:
        from app.modules.purchasing.models import Supplier

        supplier = await session.get(Supplier, data.supplier_id)
        if supplier is None or supplier.business_id != user.business_id:
            raise AppError(422, "bad_supplier", "Pick one of your suppliers.")
    bid = user.business_id

    async def owned(model: Any, ids: set[uuid.UUID], label: str) -> None:
        if not ids:
            return
        found = set(
            await session.scalars(select(model.id).where(model.business_id == bid, model.id.in_(ids)))
        )
        if found != ids:
            raise AppError(404, "not_found", f"{label} not found.")

    await owned(TaxRate, set(data.tax_ids or []), "Tax")
    await owned(Category, set(data.more_category_ids), "Category")
    await owned(ItemLabel, set(data.label_ids), "Label")
    await owned(ModifierGroup, set(data.modifier_group_ids), "Modifier group")
    branches = set(data.branch_ids)
    for variant in data.variants:
        branches |= set(variant.stock) | set(variant.shelves)
    await owned(Branch, branches, "Location")
    await owned(PriceList, {pl for v in data.variants for pl in v.prices}, "Selling price group")
    existing = {v.id for v in data.variants if v.id}
    if existing:
        mine = set(
            await session.scalars(
                select(Variant.id).where(Variant.product_id == product_id, Variant.id.in_(existing))
            )
            if product_id
            else []
        )
        if mine != existing:
            raise AppError(404, "not_found", "Variant not found.")
    if data.price_type == "per_unit":
        measure = await session.get(Unit, data.unit_id) if data.unit_id else None
        if measure is None or not measure.allow_decimal:
            raise AppError(422, "no_unit", "Pick the unit it is measured in, e.g. Gram.")
    if data.unit_id:
        unit = await session.get(Unit, data.unit_id)
        if unit and not unit.allow_decimal:
            for variant in data.variants:
                if any(q != q.to_integral_value() for q in variant.stock.values()):
                    raise AppError(422, "whole_numbers", f"{unit.name} is counted in whole numbers.")
    barcodes = {code for v in data.variants for code in v.barcodes()}
    for field, codes in (("sku", {v.sku for v in data.variants if v.sku}), ("barcode", barcodes)):
        if not codes:
            continue
        column = getattr(Variant, field)
        query = select(column).where(
            Variant.business_id == bid, func.lower(column).in_([c.lower() for c in codes])
        )
        if product_id:
            query = query.where(Variant.product_id != product_id)
        taken = await session.scalar(query.limit(1))
        if taken:
            label = "SKU" if field == "sku" else "Barcode"
            raise AppError(409, f"{field}_taken", f"{label} {taken} is already used by another item.")
    kept = {v.id for v in data.variants if v.id and "packs" not in v.model_fields_set}
    if used := await packs.taken(session, bid, barcodes, product_id=product_id, kept=kept):
        raise AppError(409, "barcode_taken", f"Barcode {used} is already used by another item.")


def _apply(product: Product, data: ProductIn) -> None:
    product.name = data.name
    product.description = data.description or None
    product.category_id = data.category_id
    product.brand_id = data.brand_id
    product.unit_id = data.unit_id
    product.image = data.image
    product.thumbnail = data.thumbnail if data.image else None
    product.option_names = list(data.option_names)
    product.age_restricted = data.age_restricted
    product.track_stock = data.track_stock
    product.tax_ids = None if data.tax_ids is None else [str(t) for t in data.tax_ids]
    product.all_locations = data.all_locations
    if "supplier_id" in data.model_fields_set:
        product.supplier_id = data.supplier_id
    product.is_active = data.is_active
    # Left out by an older app: as it was.
    sent = data.model_fields_set
    if "alternate_name" in sent:
        product.alternate_name = data.alternate_name or None
    if "color" in sent:
        product.color = data.color.upper() if data.color else None
    if "price_type" in sent:
        product.variable_price = data.price_type == "variable"
    if "show_on_pos" in sent:
        product.show_on_pos = data.show_on_pos
    if "is_revenue" in sent:
        product.is_revenue = data.is_revenue
    if "minimum_age" in sent:
        product.minimum_age = data.minimum_age
    if "auto_availability" in sent:
        product.auto_availability = data.auto_availability


async def _save_links(session: AsyncSession, product: Product, data: ProductIn) -> None:
    sent = data.model_fields_set
    # Its main category isn't one of the others too.
    more = (
        set(data.more_category_ids)
        if "more_category_ids" in sent
        else set(
            await session.scalars(
                select(ProductCategory.category_id).where(ProductCategory.product_id == product.id)
            )
        )
    )
    await session.execute(delete(ProductCategory).where(ProductCategory.product_id == product.id))
    session.add_all(
        ProductCategory(product_id=product.id, category_id=c) for c in more - {product.category_id}
    )
    if "label_ids" in sent:
        await session.execute(delete(ProductLabel).where(ProductLabel.product_id == product.id))
        session.add_all(ProductLabel(product_id=product.id, label_id=i) for i in set(data.label_ids))
    if "modifier_group_ids" in sent:
        await session.execute(
            delete(ProductModifierGroup).where(ProductModifierGroup.product_id == product.id)
        )
        session.add_all(
            ProductModifierGroup(product_id=product.id, group_id=i) for i in set(data.modifier_group_ids)
        )


async def _save_children(session: AsyncSession, user: User, product: Product, data: ProductIn) -> None:
    await _save_links(session, product, data)
    await session.execute(delete(ProductBranch).where(ProductBranch.product_id == product.id))
    if not data.all_locations:
        session.add_all(ProductBranch(product_id=product.id, branch_id=b) for b in set(data.branch_ids))
    current = {
        v.id: v for v in await session.scalars(select(Variant).where(Variant.product_id == product.id))
    }
    keep = {v.id for v in data.variants if v.id}
    for variant_id, gone in current.items():
        if variant_id not in keep:
            await session.delete(gone)
    # All of them first: a barcode can move from one variant to another.
    await packs.clear(session, {v.id for v in data.variants if v.id and "packs" in v.model_fields_set})
    await session.flush()
    for position, item in enumerate(data.variants):
        row = current.get(item.id) if item.id else None
        is_new = row is None
        if row is None:
            row = Variant(business_id=user.business_id, product_id=product.id)
            session.add(row)
        row.option_values = list(item.option_values)
        row.sku, row.barcode = item.sku, item.barcode
        row.price, row.cost = item.price, item.cost
        row.volume_ml, row.reorder_point = item.volume_ml, item.reorder_point
        row.is_active, row.sort_order = item.is_active, position
        if "available" in item.model_fields_set:
            row.available = item.available
        if "age_restricted" in item.model_fields_set:
            row.age_restricted = item.age_restricted
        if "image" in item.model_fields_set:
            row.image = item.image
            row.thumbnail = item.thumbnail if item.image else None
            # Registers look at the item for a new picture.
            product.updated_at = utcnow()
        if "supplier_code" in item.model_fields_set:
            row.supplier_code = item.supplier_code or None
        await session.flush()
        if "packs" in item.model_fields_set:
            packs.add(session, user.business_id, row.id, item.packs)
        await session.execute(delete(PriceListPrice).where(PriceListPrice.variant_id == row.id))
        session.add_all(
            PriceListPrice(price_list_id=list_id, variant_id=row.id, price=price)
            for list_id, price in item.prices.items()
        )
        if is_new and data.track_stock:
            for branch_id, quantity in item.stock.items():
                if quantity:
                    await change_stock(
                        session,
                        business_id=user.business_id,
                        variant_id=row.id,
                        branch_id=branch_id,
                        reason="initial",
                        set_to=quantity,
                        user_id=user.id,
                    )
        for branch_id, shelf in item.shelves.items():
            level = await session.get(StockLevel, (row.id, branch_id))
            if level is None:
                if not shelf:
                    continue
                level = StockLevel(
                    variant_id=row.id,
                    branch_id=branch_id,
                    business_id=user.business_id,
                    quantity=Decimal(0),
                )
                session.add(level)
            level.bin_location = shelf or None


async def _product(session: AsyncSession, user: User, product_id: uuid.UUID) -> Product:
    product = await session.get(Product, product_id)
    if product is None or product.business_id != user.business_id:
        raise AppError(404, "not_found", "Item not found.")
    return product


def price_type(product: Product, by_measure: bool | None) -> PriceType:
    if product.variable_price:
        return "variable"
    return "per_unit" if by_measure else "fixed"


async def product_out(session: AsyncSession, product: Product, *, show_cost: bool) -> ProductOut:
    variants = list(
        await session.scalars(
            select(Variant).where(Variant.product_id == product.id).order_by(Variant.sort_order, Variant.id)
        )
    )
    ids = [v.id for v in variants]
    stock: dict[uuid.UUID, dict[uuid.UUID, Decimal]] = {}
    shelves: dict[uuid.UUID, dict[uuid.UUID, str]] = {}
    pictures: dict[uuid.UUID, tuple[str | None, str | None]] = {}
    prices: dict[uuid.UUID, dict[uuid.UUID, Decimal]] = {}
    if ids:
        for variant_id, branch_id, quantity, shelf in await session.execute(
            select(
                StockLevel.variant_id, StockLevel.branch_id, StockLevel.quantity, StockLevel.bin_location
            ).where(StockLevel.variant_id.in_(ids))
        ):
            stock.setdefault(variant_id, {})[branch_id] = quantity
            if shelf:
                shelves.setdefault(variant_id, {})[branch_id] = shelf
        for variant_id, image, thumbnail in await session.execute(
            select(Variant.id, Variant.image, Variant.thumbnail).where(
                Variant.id.in_(ids), Variant.image.is_not(None)
            )
        ):
            pictures[variant_id] = (image, thumbnail)
        for variant_id, list_id, price in await session.execute(
            select(PriceListPrice.variant_id, PriceListPrice.price_list_id, PriceListPrice.price).where(
                PriceListPrice.variant_id.in_(ids)
            )
        ):
            prices.setdefault(variant_id, {})[list_id] = price
    branch_ids = list(
        await session.scalars(select(ProductBranch.branch_id).where(ProductBranch.product_id == product.id))
    )
    unit = await session.get(Unit, product.unit_id) if product.unit_id else None
    of_packs = await packs.of_variants(session, ids)

    async def linked(column: Any, product_column: Any) -> list[uuid.UUID]:
        return sorted(await session.scalars(select(column).where(product_column == product.id)), key=str)

    return ProductOut(
        id=product.id,
        name=product.name,
        description=product.description,
        category_id=product.category_id,
        brand_id=product.brand_id,
        unit_id=product.unit_id,
        image=product.image,
        thumbnail=product.thumbnail,
        option_names=list(product.option_names or []),
        age_restricted=product.age_restricted,
        track_stock=product.track_stock,
        tax_ids=None if product.tax_ids is None else [uuid.UUID(t) for t in product.tax_ids],
        all_locations=product.all_locations,
        branch_ids=[] if product.all_locations else sorted(branch_ids, key=str),
        supplier_id=product.supplier_id,
        is_active=product.is_active,
        alternate_name=product.alternate_name,
        color=product.color,
        price_type=price_type(product, unit.allow_decimal if unit else None),
        show_on_pos=product.show_on_pos,
        is_revenue=product.is_revenue,
        minimum_age=product.minimum_age,
        auto_availability=product.auto_availability,
        more_category_ids=await linked(ProductCategory.category_id, ProductCategory.product_id),
        label_ids=await linked(ProductLabel.label_id, ProductLabel.product_id),
        modifier_group_ids=await linked(ProductModifierGroup.group_id, ProductModifierGroup.product_id),
        variants=[
            VariantOut(
                id=v.id,
                option_values=list(v.option_values or []),
                name=variant_name(list(v.option_values or [])),
                sku=v.sku,
                barcode=v.barcode,
                price=v.price,
                cost=v.cost if show_cost else None,
                volume_ml=v.volume_ml,
                reorder_point=v.reorder_point,
                supplier_code=v.supplier_code,
                is_active=v.is_active,
                available=v.available,
                age_restricted=v.age_restricted,
                image=pictures.get(v.id, (None, None))[0],
                thumbnail=pictures.get(v.id, (None, None))[1],
                shelves=shelves.get(v.id, {}),
                stock=stock.get(v.id, {}),
                prices=prices.get(v.id, {}),
                packs=of_packs.get(v.id, []),
            )
            for v in variants
        ],
    )


async def get_product(
    session: AsyncSession, user: User, product_id: uuid.UUID, *, show_cost: bool
) -> ProductOut:
    return await product_out(session, await _product(session, user, product_id), show_cost=show_cost)


async def add_product(session: AsyncSession, user: User, data: ProductIn) -> Product:
    """Checks and adds an item without committing (the import adds many in one go)."""
    await _check_refs(session, user, data, None)
    if data.is_active:
        await check_limit(session, user.business_id, "products")
    product = Product(business_id=user.business_id)
    _apply(product, data)
    session.add(product)
    await session.flush()
    await _save_children(session, user, product, data)
    await session.flush()
    return product


async def create_product(session: AsyncSession, user: User, data: ProductIn) -> ProductOut:
    product = await add_product(session, user, data)
    await session.commit()
    return await product_out(session, product, show_cost=True)


async def update_product(
    session: AsyncSession, user: User, product_id: uuid.UUID, data: ProductIn
) -> ProductOut:
    product = await _product(session, user, product_id)
    await _check_refs(session, user, data, product.id)
    if data.is_active and not product.is_active:
        await check_limit(session, user.business_id, "products")
    _apply(product, data)
    await _save_children(session, user, product, data)
    await session.commit()
    return await product_out(session, product, show_cost=True)


async def set_available(session: AsyncSession, user: User, variant_id: uuid.UUID, available: bool) -> None:
    variant = await session.get(Variant, variant_id)
    if variant is None or variant.business_id != user.business_id:
        raise AppError(404, "not_found", "Variant not found.")
    variant.available = available
    await session.commit()


async def delete_product(session: AsyncSession, user: User, product_id: uuid.UUID) -> None:
    product = await _product(session, user, product_id)
    await session.delete(product)
    await session.commit()


BULK_PART = 1000


async def bulk(session: AsyncSession, user: User, data: BulkAction) -> BulkResult:
    if data.match is not None:
        query, _ = _filtered(user, **data.match.model_dump())
        found = list(await session.scalars(query.with_only_columns(Product.id)))
    else:
        owned = select(Product.id).where(Product.business_id == user.business_id)
        found = list(await session.scalars(owned.where(Product.id.in_(set(data.ids)))))
    if data.action == "set_category" and data.value:
        await _get(session, user, Category, data.value)
    elif data.action == "set_brand" and data.value:
        await _get(session, user, Brand, data.value)
    elif data.action.endswith("_label") and data.value:
        await _get(session, user, ItemLabel, data.value)
    elif data.action.endswith("_modifier_group") and data.value:
        await modifiers.get_group(session, user, data.value)
    elif data.action.endswith("_location") and data.value:
        branch = await session.get(Branch, data.value)
        if branch is None or branch.business_id != user.business_id:
            raise AppError(404, "not_found", "Location not found.")
    result = BulkResult(changed=0)
    for start in range(0, len(found), BULK_PART):
        await _bulk_part(session, user, data, found[start : start + BULK_PART], result)
    await session.commit()
    return result


async def _bulk_part(
    session: AsyncSession, user: User, data: BulkAction, ids: list[uuid.UUID], result: BulkResult
) -> None:
    where = Product.id.in_(ids)
    changed = len(ids)
    if data.action == "delete":
        await session.execute(delete(Product).where(where))
    elif data.action == "archive":
        await session.execute(update(Product).where(where).values(is_active=False))
    elif data.action == "activate":
        changed = await _activate(session, user, ids, result)
    elif data.action in ("age_on", "age_off"):
        await session.execute(update(Product).where(where).values(age_restricted=data.action == "age_on"))
        if data.action == "age_off":
            await session.execute(
                update(Variant).where(Variant.product_id.in_(ids)).values(age_restricted=False)
            )
    elif data.action == "set_category":
        await session.execute(update(Product).where(where).values(category_id=data.value))
    elif data.action == "set_brand":
        await session.execute(update(Product).where(where).values(brand_id=data.value))
    elif data.action in ("available", "unavailable"):
        await session.execute(
            update(Variant).where(Variant.product_id.in_(ids)).values(available=data.action == "available")
        )
    elif data.action in ("show_on_pos", "hide_on_pos"):
        await session.execute(update(Product).where(where).values(show_on_pos=data.action == "show_on_pos"))
    elif data.action.endswith("_label"):
        await session.execute(
            delete(ProductLabel).where(ProductLabel.label_id == data.value, ProductLabel.product_id.in_(ids))
        )
        if data.action == "add_label":
            session.add_all(ProductLabel(product_id=i, label_id=data.value) for i in ids)
    elif data.action.endswith("_modifier_group"):
        await session.execute(
            delete(ProductModifierGroup).where(
                ProductModifierGroup.group_id == data.value, ProductModifierGroup.product_id.in_(ids)
            )
        )
        if data.action == "add_modifier_group":
            session.add_all(ProductModifierGroup(product_id=i, group_id=data.value) for i in ids)
    elif data.action == "add_location" and data.value:
        changed = await _add_location(session, ids, data.value)
    elif data.action == "remove_location" and data.value:
        changed = await _remove_location(session, user, ids, data.value, result)
    elif data.action == "set_price":
        priced: ColumnElement[bool] = Variant.product_id.in_(ids)
        if data.only_unpriced:
            priced = and_(priced, Variant.price <= 0)
        touched = set(await session.scalars(select(Variant.product_id).where(priced)))
        await session.execute(update(Variant).where(priced).values(price=data.price))
        # The product counts as changed too ("Recently changed").
        await session.execute(update(Product).where(Product.id.in_(touched)).values(updated_at=utcnow()))
        changed = len(touched)
        if data.activate:
            await _activate(session, user, list(touched), result)
    result.changed += changed


async def _sold_at(
    session: AsyncSession, ids: list[uuid.UUID]
) -> tuple[set[uuid.UUID], dict[uuid.UUID, set[uuid.UUID]]]:
    """The products sold at every location, and the locations of each of the others."""
    everywhere = set(
        await session.scalars(select(Product.id).where(Product.id.in_(ids), Product.all_locations.is_(True)))
    )
    places: dict[uuid.UUID, set[uuid.UUID]] = {i: set() for i in ids if i not in everywhere}
    for product_id, branch_id in await session.execute(
        select(ProductBranch.product_id, ProductBranch.branch_id).where(ProductBranch.product_id.in_(places))
    ):
        places[product_id].add(branch_id)
    return everywhere, places


async def _add_location(session: AsyncSession, ids: list[uuid.UUID], branch_id: uuid.UUID) -> int:
    _, places = await _sold_at(session, ids)
    new = [i for i, at in places.items() if branch_id not in at]
    session.add_all(ProductBranch(product_id=i, branch_id=branch_id) for i in new)
    await session.execute(update(Product).where(Product.id.in_(new)).values(updated_at=utcnow()))
    return len(new)


async def _remove_location(
    session: AsyncSession, user: User, ids: list[uuid.UUID], branch_id: uuid.UUID, result: BulkResult
) -> int:
    """Not sold here any more. Its stock count here stays, and so does a product's only location."""
    everywhere, places = await _sold_at(session, ids)
    others = {
        i: is_open
        for i, is_open in await session.execute(
            select(Branch.id, Branch.is_active).where(
                Branch.business_id == user.business_id, Branch.id != branch_id
            )
        )
    }
    here = {i for i, at in places.items() if branch_id in at} | everywhere
    left = {i: set(others) if i in everywhere else places[i] - {branch_id} for i in here}
    done = [i for i, at in left.items() if any(others.get(b) for b in at)]
    split = [i for i in done if i in everywhere]
    session.add_all(ProductBranch(product_id=i, branch_id=b) for i in split for b in others)
    await session.execute(
        delete(ProductBranch).where(ProductBranch.branch_id == branch_id, ProductBranch.product_id.in_(done))
    )
    await session.execute(update(Product).where(Product.id.in_(split)).values(all_locations=False))
    await session.execute(update(Product).where(Product.id.in_(done)).values(updated_at=utcnow()))
    result.only_location += len(here) - len(done)
    return len(done)


async def _activate(session: AsyncSession, user: User, ids: list[uuid.UUID], result: BulkResult) -> int:
    """Back on sale, except products with a $0 variant: a cashier would give those away."""
    free = set(
        await session.scalars(
            select(Variant.product_id)
            .join(Product, Product.id == Variant.product_id)
            .where(
                Variant.product_id.in_(ids),
                Variant.is_active,
                Variant.price <= 0,
                Product.variable_price.is_(False),
                Product.is_active.is_(False),
            )
        )
    )
    ready = [i for i in ids if i not in free]
    where = Product.id.in_(ready)
    inactive = await session.scalar(select(func.count()).where(where, Product.is_active.is_(False)))
    if inactive:
        await check_limit(session, user.business_id, "products", adding=inactive)
        await session.execute(update(Product).where(where).values(is_active=True))
    result.unpriced += len(free)
    return len(ready)


def _stock_per_variant(business_id: uuid.UUID, branch_id: uuid.UUID | None) -> Any:
    join_on = [StockLevel.variant_id == Variant.id]
    if branch_id:
        join_on.append(StockLevel.branch_id == branch_id)
    return (
        select(
            Variant.product_id.label("pid"),
            Variant.price.label("price"),
            Variant.cost.label("cost"),
            Variant.sku.label("sku"),
            Variant.reorder_point.label("reorder_point"),
            func.coalesce(func.sum(StockLevel.quantity), 0).label("qty"),
        )
        .select_from(Variant)
        .outerjoin(StockLevel, and_(*join_on))
        .where(Variant.business_id == business_id, Variant.is_active)
        .group_by(
            Variant.id,
            Variant.product_id,
            Variant.price,
            Variant.cost,
            Variant.sku,
            Variant.reorder_point,
        )
        .subquery()
    )


ProductStatus = Literal["active", "archived", "all"]
StockStatus = StockFilter
ProductSort = Literal["name", "-name", "price", "-price", "stock", "-stock", "sold", "-sold", "-updated"]


def _needs(user: User, what: StockStatus, per_product: Subquery) -> ColumnElement[bool]:
    """The products behind one choice of the stock filter (and behind the count above the list)."""
    if what == "low":
        return and_(Product.track_stock, per_product.c.low == 1)
    if what == "out":
        return and_(Product.track_stock, per_product.c.qty <= 0)
    mine = select(Variant.product_id).where(Variant.business_id == user.business_id, Variant.is_active)
    if what == "unavailable":
        empty = and_(Product.auto_availability, Product.track_stock, per_product.c.qty <= 0)
        return or_(Product.id.in_(mine.where(Variant.available.is_(False))), empty)
    if what == "no_price":
        return and_(per_product.c.pmin <= 0, Product.variable_price.is_(False))
    if what == "no_barcode":
        other = select(VariantPack.variant_id).where(
            VariantPack.business_id == user.business_id,
            VariantPack.units == 1,
            VariantPack.barcode.is_not(None),
        )
        return Product.id.in_(mine.where(Variant.barcode.is_(None), Variant.id.not_in(other)))
    return true()


def _filtered(
    user: User,
    *,
    search: str | None,
    category_id: uuid.UUID | None,
    brand_id: uuid.UUID | None,
    branch_id: uuid.UUID | None,
    status: ProductStatus,
    stock: StockStatus,
    label_id: uuid.UUID | None = None,
    modifier_group_id: uuid.UUID | None = None,
) -> tuple[Select[*tuple[Any, ...]], Subquery]:
    """The products these filters show, with each one's prices and stock."""
    per_variant = _stock_per_variant(user.business_id, branch_id)
    low_case = case(
        (and_(per_variant.c.reorder_point.is_not(None), per_variant.c.qty <= per_variant.c.reorder_point), 1),
        else_=0,
    )
    per_product = (
        select(
            per_variant.c.pid,
            func.count().label("n"),
            func.min(per_variant.c.price).label("pmin"),
            func.max(per_variant.c.price).label("pmax"),
            func.min(per_variant.c.cost).label("cmin"),
            func.max(per_variant.c.cost).label("cmax"),
            func.min(per_variant.c.sku).label("sku"),
            func.sum(per_variant.c.qty).label("qty"),
            func.max(low_case).label("low"),
        )
        .group_by(per_variant.c.pid)
        .subquery()
    )
    query = (
        select(Product, Category.name, Brand.name, per_product)
        .outerjoin(per_product, per_product.c.pid == Product.id)
        .outerjoin(Category, Category.id == Product.category_id)
        .outerjoin(Brand, Brand.id == Product.brand_id)
        .where(Product.business_id == user.business_id)
    )
    if status != "all":
        query = query.where(Product.is_active.is_(status == "active"))
    if search and search.strip():
        text = search.strip().lower()
        codes = select(Variant.product_id).where(
            Variant.business_id == user.business_id,
            or_(
                func.lower(Variant.sku) == text,
                func.lower(Variant.barcode) == text,
                packs.has_code(user.business_id, text),
            ),
        )
        query = query.where(or_(func.lower(Product.name).like(f"%{text}%"), Product.id.in_(codes)))
    if category_id:
        children = select(Category.id).where(Category.parent_id == category_id)
        also = select(ProductCategory.product_id).where(
            or_(ProductCategory.category_id == category_id, ProductCategory.category_id.in_(children))
        )
        query = query.where(
            or_(Product.category_id == category_id, Product.category_id.in_(children), Product.id.in_(also))
        )
    if label_id:
        query = query.where(
            Product.id.in_(select(ProductLabel.product_id).where(ProductLabel.label_id == label_id))
        )
    if modifier_group_id:
        query = query.where(
            Product.id.in_(
                select(ProductModifierGroup.product_id).where(
                    ProductModifierGroup.group_id == modifier_group_id
                )
            )
        )
    if brand_id:
        query = query.where(Product.brand_id == brand_id)
    if branch_id:
        here = select(ProductBranch.product_id).where(ProductBranch.branch_id == branch_id)
        query = query.where(or_(Product.all_locations, Product.id.in_(here)))
    if stock != "all":
        query = query.where(_needs(user, stock, per_product))
    return query, per_product


async def product_counts(session: AsyncSession, user: User, **filters: Any) -> ProductCounts:
    query, per_product = _filtered(user, stock="all", **filters)
    kinds: tuple[StockStatus, ...] = ("low", "out", "no_price", "no_barcode")
    row = (
        await session.execute(
            query.with_only_columns(
                func.count().label("all"),
                *(
                    func.coalesce(func.sum(case((_needs(user, kind, per_product), 1), else_=0)), 0).label(
                        kind
                    )
                    for kind in kinds
                ),
                maintain_column_froms=True,
            )
        )
    ).one()
    return ProductCounts.model_validate(dict(row._mapping))


async def list_products(
    session: AsyncSession,
    user: User,
    *,
    search: str | None,
    category_id: uuid.UUID | None,
    brand_id: uuid.UUID | None,
    branch_id: uuid.UUID | None,
    status: ProductStatus,
    stock: StockStatus,
    sort: ProductSort,
    page: int,
    page_size: int,
    label_id: uuid.UUID | None = None,
    modifier_group_id: uuid.UUID | None = None,
    show_cost: bool = False,
) -> ProductPage:
    query, per_product = _filtered(
        user,
        search=search,
        category_id=category_id,
        brand_id=brand_id,
        branch_id=branch_id,
        status=status,
        stock=stock,
        label_id=label_id,
        modifier_group_id=modifier_group_id,
    )
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    if sort in ("sold", "-sold"):
        lately = await sold.totals(session, user, branch_id)
        query = query.outerjoin(lately, lately.c.pid == Product.id)
        n = func.coalesce(lately.c.n, 0)
        by_sold = [n if sort == "sold" else n.desc(), func.lower(Product.name)]
    else:
        by_sold = []
    order: dict[str, Sequence[Any]] = {
        "sold": by_sold,
        "-sold": by_sold,
        "name": [func.lower(Product.name)],
        "-name": [func.lower(Product.name).desc()],
        "price": [per_product.c.pmin],
        "-price": [per_product.c.pmax.desc()],
        "stock": [per_product.c.qty],
        "-stock": [per_product.c.qty.desc()],
        "-updated": [Product.updated_at.desc()],
    }
    rows = (
        await session.execute(
            query.order_by(*order[sort], Product.id).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    can_sell = set(
        await session.scalars(
            select(Variant.product_id).where(
                Variant.product_id.in_([row[0].id for row in rows]), Variant.is_active, Variant.available
            )
        )
    )
    checked = set(
        await session.scalars(
            select(Variant.product_id).where(
                Variant.product_id.in_([row[0].id for row in rows]), Variant.age_restricted
            )
        )
    )
    _, places = await _sold_at(session, [row[0].id for row in rows])
    items = []
    for row in rows:
        product: Product = row[0]
        count = row.n or 0
        items.append(
            ProductRow(
                id=product.id,
                name=product.name,
                thumbnail=product.thumbnail,
                category=row[1],
                brand=row[2],
                sku=row.sku if count == 1 else None,
                variants=count,
                price_min=row.pmin or Decimal(0),
                price_max=row.pmax or Decimal(0),
                cost_min=row.cmin if show_cost else None,
                cost_max=row.cmax if show_cost else None,
                all_locations=product.all_locations,
                branch_ids=sorted(places.get(product.id, ()), key=str),
                stock=Decimal(row.qty or 0) if product.track_stock else None,
                low_stock=bool(product.track_stock and row.low),
                age_restricted=product.age_restricted or product.id in checked,
                is_active=product.is_active,
                variable_price=product.variable_price,
                show_on_pos=product.show_on_pos,
                minimum_age=product.minimum_age,
                available=product.id in can_sell
                and not (product.auto_availability and product.track_stock and Decimal(row.qty or 0) <= 0),
            )
        )
    return ProductPage(items=items, total=total, page=page, page_size=page_size)


async def find_variants(
    session: AsyncSession,
    user: User,
    *,
    search: str,
    branch_id: uuid.UUID | None,
    limit: int,
    on_pos: bool = False,
) -> list[VariantHit]:
    """Exact barcode / SKU first (a scan), then names containing the words."""
    text = search.strip()
    if not text:
        return []
    lower = text.lower()
    exact = or_(
        func.lower(Variant.barcode) == lower,
        func.lower(Variant.sku) == lower,
        packs.has_code(user.business_id, lower),
    )
    words = [w for w in lower.split() if w][:5]
    # Each word in the item name or in a variant value ("geek mango").
    values = func.lower(cast(Variant.option_values, String))
    name_match = and_(*[or_(func.lower(Product.name).like(f"%{w}%"), values.like(f"%{w}%")) for w in words])
    hits = await variant_hits(
        session,
        user.business_id,
        branch_id,
        where=[or_(exact, name_match), Product.show_on_pos.is_(True) if on_pos else true()],
        order_by=[case((exact, 0), else_=1), func.lower(Product.name), Variant.sort_order],
        limit=limit,
    )
    for hit in hits:
        hit.pack = next((p for p in hit.packs if p.barcode and p.barcode.lower() == lower), None)
    return hits


def can_be_sold(product: Product, variant: Variant, on_hand: Decimal) -> bool:
    """Not switched off, and not empty when the item follows its stock."""
    return variant.available and not (product.auto_availability and product.track_stock and on_hand <= 0)


async def variant_hits(
    session: AsyncSession,
    business_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    *,
    where: Sequence[ColumnElement[bool]],
    order_by: Sequence[Any],
    limit: int,
) -> list[VariantHit]:
    """Active variants with their price and stock at a location (or everywhere)."""
    qty_where = [StockLevel.variant_id == Variant.id]
    if branch_id:
        qty_where.append(StockLevel.branch_id == branch_id)
    qty = (
        select(func.coalesce(func.sum(StockLevel.quantity), 0))
        .where(and_(*qty_where))
        .correlate(Variant)
        .scalar_subquery()
    )
    rows = await session.execute(
        select(
            Variant,
            Product,
            Variant.thumbnail,
            Unit.abbreviation,
            Unit.allow_decimal,
            Category.color,
            qty.label("qty"),
        )
        .join(Product, Product.id == Variant.product_id)
        .outerjoin(Unit, Unit.id == Product.unit_id)
        .outerjoin(Category, Category.id == Product.category_id)
        .where(
            Variant.business_id == business_id,
            Variant.is_active,
            Product.is_active,
            *where,
        )
        .order_by(*order_by)
        .limit(limit)
    )
    found = rows.all()
    prices = await location_prices(session, business_id, branch_id, [variant.id for variant, *_ in found])
    groups = await modifiers.of_products(session, business_id, {product.id for _, product, *_ in found})
    of_packs = await packs.of_variants(session, [variant.id for variant, *_ in found])
    return [
        VariantHit(
            variant_id=variant.id,
            product_id=product.id,
            product_name=product.name,
            variant_name=variant_name(list(variant.option_values or [])),
            sku=variant.sku,
            barcode=variant.barcode,
            price=prices.get(variant.id, variant.price),
            base_price=variant.price,
            thumbnail=picture or product.thumbnail,
            unit=unit,
            allow_decimal=bool(decimals),
            track_stock=product.track_stock,
            stock=Decimal(quantity) if product.track_stock else None,
            reorder_point=variant.reorder_point,
            alternate_name=product.alternate_name,
            color=product.color or color,
            price_type=price_type(product, decimals),
            show_on_pos=product.show_on_pos,
            age_restricted=product.age_restricted or variant.age_restricted,
            available=can_be_sold(product, variant, Decimal(quantity)),
            modifier_groups=groups.get(product.id, []),
            packs=of_packs.get(variant.id, []),
        )
        for variant, product, picture, unit, decimals, color, quantity in found
    ]


async def variant_prices(
    session: AsyncSession, user: User, *, ids: Sequence[uuid.UUID], branch_id: uuid.UUID | None
) -> dict[uuid.UUID, Decimal]:
    rows = await session.execute(
        select(Variant.id, Variant.price).where(Variant.business_id == user.business_id, Variant.id.in_(ids))
    )
    base = {variant_id: price for variant_id, price in rows}
    special = await location_prices(session, user.business_id, branch_id, base)
    return {variant_id: special.get(variant_id, price) for variant_id, price in base.items()}


async def active_product_count(session: AsyncSession, business_id: object) -> int:
    return (
        await session.scalar(
            select(func.count(Product.id)).where(Product.business_id == business_id, Product.is_active)
        )
        or 0
    )
