"""The item library. Every query is limited to the user's business."""

import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import Select, String, Subquery, and_, case, cast, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.database import utcnow
from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.billing.service import check_limit
from app.modules.business.models import Branch
from app.modules.catalog.models import (
    Brand,
    Category,
    ItemOption,
    PriceList,
    PriceListPrice,
    Product,
    ProductBranch,
    Unit,
    Variant,
)
from app.modules.catalog.pricing import location_prices
from app.modules.catalog.schemas import (
    BrandIn,
    BrandOut,
    BulkAction,
    BulkResult,
    CategoryIn,
    CategoryOut,
    OptionIn,
    OptionOut,
    PriceListIn,
    PriceListOut,
    ProductIn,
    ProductOut,
    ProductPage,
    ProductRow,
    UnitIn,
    UnitOut,
    VariantHit,
    VariantOut,
)
from app.modules.inventory.models import StockLevel
from app.modules.inventory.service import change_stock, variant_name
from app.modules.shop_settings.models import TaxRate

MAX_LIST_ROWS = 500  # categories, brands, units, options, price lists per shop
DEFAULT_UNITS = [
    ("Each", "ea", False),
    ("Milliliter", "ml", True),
    ("Gram", "g", True),
    ("Ounce", "oz", True),
]

LABELS: dict[type, str] = {
    Category: "category",
    Brand: "brand",
    Unit: "unit",
    ItemOption: "option",
    PriceList: "price list",
}


async def _get[T: (Category, Brand, Unit, ItemOption, PriceList)](
    session: AsyncSession, user: User, model: type[T], item_id: uuid.UUID
) -> T:
    row = await session.get(model, item_id)
    if row is None or row.business_id != user.business_id:
        raise AppError(404, "not_found", f"{LABELS[model].capitalize()} not found.")
    return row


async def _unique_name[T: (Category, Brand, Unit, ItemOption, PriceList)](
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


async def _room[T: (Category, Brand, Unit, ItemOption, PriceList)](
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


async def list_categories(session: AsyncSession, user: User) -> list[CategoryOut]:
    counts = await _product_counts(session, user, Product.category_id)
    rows = await session.scalars(
        select(Category).where(Category.business_id == user.business_id).order_by(func.lower(Category.name))
    )
    return [
        CategoryOut(id=c.id, name=c.name, parent_id=c.parent_id, color=c.color, products=counts.get(c.id, 0))
        for c in rows
    ]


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
        row = Category(business_id=user.business_id)
        session.add(row)
    row.name, row.parent_id, row.color = data.name, data.parent_id, data.color
    await session.commit()
    counts = await _product_counts(session, user, Product.category_id)
    return CategoryOut(
        id=row.id, name=row.name, parent_id=row.parent_id, color=row.color, products=counts.get(row.id, 0)
    )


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
    """A shop's first look at units gets Each / ml / g / oz."""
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


async def delete_row[T: (Category, Brand, Unit, ItemOption, PriceList)](
    session: AsyncSession, user: User, model: type[T], item_id: uuid.UUID
) -> None:
    """Products keep working: their category / brand / unit is cleared; price list prices go with the list."""
    row = await _get(session, user, model, item_id)
    # Done here too (not only by the database), so it's the same on every database.
    if model is Category:
        await session.execute(update(Category).where(Category.parent_id == row.id).values(parent_id=None))
        await session.execute(update(Product).where(Product.category_id == row.id).values(category_id=None))
    elif model is Brand:
        await session.execute(update(Product).where(Product.brand_id == row.id).values(brand_id=None))
    elif model is Unit:
        await session.execute(update(Product).where(Product.unit_id == row.id).values(unit_id=None))
    elif model is PriceList:
        await session.execute(update(Branch).where(Branch.price_list_id == row.id).values(price_list_id=None))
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
    branches = set(data.branch_ids)
    for variant in data.variants:
        branches |= set(variant.stock)
    await owned(Branch, branches, "Location")
    await owned(PriceList, {pl for v in data.variants for pl in v.prices}, "Price list")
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
    if data.unit_id:
        unit = await session.get(Unit, data.unit_id)
        if unit and not unit.allow_decimal:
            for variant in data.variants:
                if any(q != q.to_integral_value() for q in variant.stock.values()):
                    raise AppError(422, "whole_numbers", f"{unit.name} is counted in whole numbers.")
    for field in ("sku", "barcode"):
        codes = {getattr(v, field) for v in data.variants if getattr(v, field)}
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


async def _save_children(session: AsyncSession, user: User, product: Product, data: ProductIn) -> None:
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
        if "supplier_code" in item.model_fields_set:
            row.supplier_code = item.supplier_code or None
        await session.flush()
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


async def _product(session: AsyncSession, user: User, product_id: uuid.UUID) -> Product:
    product = await session.get(Product, product_id)
    if product is None or product.business_id != user.business_id:
        raise AppError(404, "not_found", "Item not found.")
    return product


async def product_out(session: AsyncSession, product: Product, *, show_cost: bool) -> ProductOut:
    variants = list(
        await session.scalars(
            select(Variant).where(Variant.product_id == product.id).order_by(Variant.sort_order, Variant.id)
        )
    )
    ids = [v.id for v in variants]
    stock: dict[uuid.UUID, dict[uuid.UUID, Decimal]] = {}
    prices: dict[uuid.UUID, dict[uuid.UUID, Decimal]] = {}
    if ids:
        for variant_id, branch_id, quantity in await session.execute(
            select(StockLevel.variant_id, StockLevel.branch_id, StockLevel.quantity).where(
                StockLevel.variant_id.in_(ids)
            )
        ):
            stock.setdefault(variant_id, {})[branch_id] = quantity
        for variant_id, list_id, price in await session.execute(
            select(PriceListPrice.variant_id, PriceListPrice.price_list_id, PriceListPrice.price).where(
                PriceListPrice.variant_id.in_(ids)
            )
        ):
            prices.setdefault(variant_id, {})[list_id] = price
    branch_ids = list(
        await session.scalars(select(ProductBranch.branch_id).where(ProductBranch.product_id == product.id))
    )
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
                stock=stock.get(v.id, {}),
                prices=prices.get(v.id, {}),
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
    elif data.action == "set_category":
        await session.execute(update(Product).where(where).values(category_id=data.value))
    elif data.action == "set_brand":
        await session.execute(update(Product).where(where).values(brand_id=data.value))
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
            Variant.sku.label("sku"),
            Variant.reorder_point.label("reorder_point"),
            func.coalesce(func.sum(StockLevel.quantity), 0).label("qty"),
        )
        .select_from(Variant)
        .outerjoin(StockLevel, and_(*join_on))
        .where(Variant.business_id == business_id, Variant.is_active)
        .group_by(Variant.id, Variant.product_id, Variant.price, Variant.sku, Variant.reorder_point)
        .subquery()
    )


ProductStatus = Literal["active", "archived", "all"]
StockStatus = Literal["all", "low", "out"]
ProductSort = Literal["name", "-name", "price", "-price", "stock", "-stock", "-updated"]


def _filtered(
    user: User,
    *,
    search: str | None,
    category_id: uuid.UUID | None,
    brand_id: uuid.UUID | None,
    branch_id: uuid.UUID | None,
    status: ProductStatus,
    stock: StockStatus,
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
            or_(func.lower(Variant.sku) == text, func.lower(Variant.barcode) == text),
        )
        query = query.where(or_(func.lower(Product.name).like(f"%{text}%"), Product.id.in_(codes)))
    if category_id:
        children = select(Category.id).where(Category.parent_id == category_id)
        query = query.where(or_(Product.category_id == category_id, Product.category_id.in_(children)))
    if brand_id:
        query = query.where(Product.brand_id == brand_id)
    if branch_id:
        here = select(ProductBranch.product_id).where(ProductBranch.branch_id == branch_id)
        query = query.where(or_(Product.all_locations, Product.id.in_(here)))
    if stock == "low":
        query = query.where(Product.track_stock, per_product.c.low == 1)
    elif stock == "out":
        query = query.where(Product.track_stock, per_product.c.qty <= 0)
    return query, per_product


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
) -> ProductPage:
    query, per_product = _filtered(
        user,
        search=search,
        category_id=category_id,
        brand_id=brand_id,
        branch_id=branch_id,
        status=status,
        stock=stock,
    )
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    order: dict[str, Sequence[Any]] = {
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
                stock=Decimal(row.qty or 0) if product.track_stock else None,
                low_stock=bool(product.track_stock and row.low),
                age_restricted=product.age_restricted,
                is_active=product.is_active,
            )
        )
    return ProductPage(items=items, total=total, page=page, page_size=page_size)


async def find_variants(
    session: AsyncSession, user: User, *, search: str, branch_id: uuid.UUID | None, limit: int
) -> list[VariantHit]:
    """Exact barcode / SKU first (a scan), then names containing the words."""
    text = search.strip()
    if not text:
        return []
    lower = text.lower()
    exact = or_(func.lower(Variant.barcode) == lower, func.lower(Variant.sku) == lower)
    words = [w for w in lower.split() if w][:5]
    # Each word in the item name or in a variant value ("geek mango").
    values = func.lower(cast(Variant.option_values, String))
    name_match = and_(*[or_(func.lower(Product.name).like(f"%{w}%"), values.like(f"%{w}%")) for w in words])
    return await variant_hits(
        session,
        user.business_id,
        branch_id,
        where=[or_(exact, name_match)],
        order_by=[case((exact, 0), else_=1), func.lower(Product.name), Variant.sort_order],
        limit=limit,
    )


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
        select(Variant, Product, Unit.abbreviation, Unit.allow_decimal, qty.label("qty"))
        .join(Product, Product.id == Variant.product_id)
        .outerjoin(Unit, Unit.id == Product.unit_id)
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
            thumbnail=product.thumbnail,
            unit=unit,
            allow_decimal=bool(decimals),
            track_stock=product.track_stock,
            stock=Decimal(quantity) if product.track_stock else None,
            reorder_point=variant.reorder_point,
        )
        for variant, product, unit, decimals, quantity in found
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
