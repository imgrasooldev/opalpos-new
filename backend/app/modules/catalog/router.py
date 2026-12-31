import uuid
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response, status

from app.core.errors import AppError
from app.core.sorting import PageSizeParam
from app.modules.auth.deps import SessionDep
from app.modules.auth.models import User
from app.modules.catalog import barcodes, modifiers, pricing, service, sold, transfer
from app.modules.catalog.models import Brand, Category, ItemLabel, ItemOption, PriceList, SavedDiscount, Unit
from app.modules.catalog.schemas import (
    AvailabilityIn,
    BarcodesIn,
    BrandIn,
    BrandOut,
    BulkAction,
    BulkResult,
    CategoryIn,
    CategoryOut,
    GroupPricePage,
    GroupPricesIn,
    GroupProductsIn,
    ImportIn,
    ImportResult,
    LabelIn,
    LabelOut,
    ModifierGroupIn,
    ModifierGroupOut,
    ModifierIn,
    ModifierOut,
    OptionIn,
    OptionOut,
    OrderIn,
    PriceListFill,
    PriceListFilled,
    PriceListIn,
    PriceListOut,
    ProductCounts,
    ProductIn,
    ProductOut,
    ProductPage,
    ProductSales,
    SavedDiscountIn,
    SavedDiscountOut,
    UnitIn,
    UnitOut,
    VariantHit,
)
from app.modules.team.permissions import allowed, can

router = APIRouter(tags=["catalog"])

View = Annotated[User, allowed("products.view")]
Add = Annotated[User, allowed("products.add")]
Edit = Annotated[User, allowed("products.edit")]
Remove = Annotated[User, allowed("products.delete")]


# ---------- Categories, brands, units, options, price lists ----------


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(user: View, session: SessionDep) -> list[CategoryOut]:
    return await service.list_categories(session, user)


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(data: CategoryIn, user: Edit, session: SessionDep) -> CategoryOut:
    return await service.save_category(session, user, data)


@router.patch("/categories/{item_id}", response_model=CategoryOut)
async def update_category(
    item_id: uuid.UUID, data: CategoryIn, user: Edit, session: SessionDep
) -> CategoryOut:
    return await service.save_category(session, user, data, item_id)


@router.delete("/categories/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(item_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    await service.delete_row(session, user, Category, item_id)


@router.get("/brands", response_model=list[BrandOut])
async def list_brands(user: View, session: SessionDep) -> list[BrandOut]:
    return await service.list_brands(session, user)


@router.post("/brands", response_model=BrandOut, status_code=status.HTTP_201_CREATED)
async def create_brand(data: BrandIn, user: Edit, session: SessionDep) -> BrandOut:
    return await service.save_brand(session, user, data)


@router.patch("/brands/{item_id}", response_model=BrandOut)
async def update_brand(item_id: uuid.UUID, data: BrandIn, user: Edit, session: SessionDep) -> BrandOut:
    return await service.save_brand(session, user, data, item_id)


@router.delete("/brands/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_brand(item_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    await service.delete_row(session, user, Brand, item_id)


@router.get("/units", response_model=list[UnitOut])
async def list_units(user: View, session: SessionDep) -> list[UnitOut]:
    return await service.list_units(session, user)


@router.post("/units", response_model=UnitOut, status_code=status.HTTP_201_CREATED)
async def create_unit(data: UnitIn, user: Edit, session: SessionDep) -> UnitOut:
    return await service.save_unit(session, user, data)


@router.patch("/units/{item_id}", response_model=UnitOut)
async def update_unit(item_id: uuid.UUID, data: UnitIn, user: Edit, session: SessionDep) -> UnitOut:
    return await service.save_unit(session, user, data, item_id)


@router.delete("/units/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_unit(item_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    await service.delete_row(session, user, Unit, item_id)


@router.get("/item-options", response_model=list[OptionOut])
async def list_options(user: View, session: SessionDep) -> list[OptionOut]:
    return await service.list_options(session, user)


@router.post("/item-options", response_model=OptionOut, status_code=status.HTTP_201_CREATED)
async def create_option(data: OptionIn, user: Edit, session: SessionDep) -> OptionOut:
    return await service.save_option(session, user, data)


@router.patch("/item-options/{item_id}", response_model=OptionOut)
async def update_option(item_id: uuid.UUID, data: OptionIn, user: Edit, session: SessionDep) -> OptionOut:
    return await service.save_option(session, user, data, item_id)


@router.delete("/item-options/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_option(item_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    await service.delete_row(session, user, ItemOption, item_id)


@router.get("/price-lists", response_model=list[PriceListOut])
async def list_price_lists(user: View, session: SessionDep) -> list[PriceListOut]:
    return await service.list_price_lists(session, user)


@router.post("/price-lists", response_model=PriceListOut, status_code=status.HTTP_201_CREATED)
async def create_price_list(data: PriceListIn, user: Edit, session: SessionDep) -> PriceListOut:
    return await service.save_price_list(session, user, data)


@router.patch("/price-lists/{item_id}", response_model=PriceListOut)
async def update_price_list(
    item_id: uuid.UUID, data: PriceListIn, user: Edit, session: SessionDep
) -> PriceListOut:
    return await service.save_price_list(session, user, data, item_id)


@router.get("/price-lists/{item_id}/prices", response_model=GroupPricePage)
async def group_prices(
    item_id: uuid.UUID,
    user: View,
    session: SessionDep,
    search: Annotated[str | None, Query(max_length=100)] = None,
    category_id: uuid.UUID | None = None,
    show: Literal["all", "set", "missing"] = "all",
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: PageSizeParam = 50,
) -> GroupPricePage:
    """Items on sale with their normal price and the one in this group. Not those priced at the register."""
    row = await service.get_price_list(session, user, item_id, None)
    return await pricing.prices_on(
        session,
        row.business_id,
        row.id,
        search=search,
        category_id=category_id,
        show=show,
        page=page,
        page_size=page_size,
    )


@router.put("/price-lists/{item_id}/prices", response_model=PriceListFilled)
async def set_group_prices(
    item_id: uuid.UUID, data: GroupPricesIn, user: Edit, session: SessionDep
) -> PriceListFilled:
    """Set the prices of some items in this group; the others stay. null: back to the normal price."""
    row = await service.get_price_list(session, user, item_id, None)
    return PriceListFilled(variants=await pricing.set_prices(session, row.business_id, row.id, data))


@router.post("/price-lists/{item_id}/fill", response_model=PriceListFilled)
async def fill_price_list(
    item_id: uuid.UUID, data: PriceListFill, user: Edit, session: SessionDep
) -> PriceListFilled:
    """Put many items on the list at once, from their normal prices (e.g. 15% lower)."""
    row = await service.get_price_list(session, user, item_id, data.category_id)
    return PriceListFilled(variants=await pricing.fill_list(session, row.business_id, row.id, data))


@router.delete("/price-lists/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_price_list(item_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    await service.delete_row(session, user, PriceList, item_id)


@router.put("/categories/order", response_model=list[CategoryOut])
async def order_categories(data: OrderIn, user: Edit, session: SessionDep) -> list[CategoryOut]:
    """Every category's id, in the order the POS shows them."""
    return await service.order_categories(session, user, data.ids)


@router.get("/labels", response_model=list[LabelOut])
async def list_labels(user: View, session: SessionDep) -> list[LabelOut]:
    return await service.list_labels(session, user)


@router.post("/labels", response_model=LabelOut, status_code=status.HTTP_201_CREATED)
async def create_label(data: LabelIn, user: Edit, session: SessionDep) -> LabelOut:
    return await service.save_label(session, user, data)


@router.patch("/labels/{item_id}", response_model=LabelOut)
async def update_label(item_id: uuid.UUID, data: LabelIn, user: Edit, session: SessionDep) -> LabelOut:
    return await service.save_label(session, user, data, item_id)


@router.delete("/labels/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_label(item_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    await service.delete_row(session, user, ItemLabel, item_id)


@router.get("/discounts", response_model=list[SavedDiscountOut])
async def list_discounts(user: View, session: SessionDep) -> list[SavedDiscountOut]:
    """Discounts with a name for the cashier to pick; send its kind and value with the cart."""
    return await service.list_discounts(session, user)


@router.post("/discounts", response_model=SavedDiscountOut, status_code=status.HTTP_201_CREATED)
async def create_discount(data: SavedDiscountIn, user: Edit, session: SessionDep) -> SavedDiscountOut:
    return await service.save_discount(session, user, data)


@router.patch("/discounts/{item_id}", response_model=SavedDiscountOut)
async def update_discount(
    item_id: uuid.UUID, data: SavedDiscountIn, user: Edit, session: SessionDep
) -> SavedDiscountOut:
    return await service.save_discount(session, user, data, item_id)


@router.delete("/discounts/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_discount(item_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    await service.delete_row(session, user, SavedDiscount, item_id)


# ---------- Modifier groups ----------


@router.get("/modifier-groups", response_model=list[ModifierGroupOut])
async def list_modifier_groups(user: View, session: SessionDep) -> list[ModifierGroupOut]:
    return await modifiers.list_groups(session, user)


@router.post("/modifier-groups", response_model=ModifierGroupOut, status_code=status.HTTP_201_CREATED)
async def create_modifier_group(data: ModifierGroupIn, user: Edit, session: SessionDep) -> ModifierGroupOut:
    return await modifiers.save_group(session, user, data)


@router.put("/modifier-groups/order", response_model=list[ModifierGroupOut])
async def order_modifier_groups(data: OrderIn, user: Edit, session: SessionDep) -> list[ModifierGroupOut]:
    """Every group's id, in the order the register asks for them."""
    return await modifiers.set_order(session, user, data.ids)


@router.get("/modifier-groups/{group_id}", response_model=ModifierGroupOut)
async def get_modifier_group(group_id: uuid.UUID, user: View, session: SessionDep) -> ModifierGroupOut:
    return await modifiers.get_group(session, user, group_id)


@router.patch("/modifier-groups/{group_id}", response_model=ModifierGroupOut)
async def update_modifier_group(
    group_id: uuid.UUID, data: ModifierGroupIn, user: Edit, session: SessionDep
) -> ModifierGroupOut:
    """Send `modifiers` to replace the whole list; leave it out to keep them."""
    return await modifiers.save_group(session, user, data, group_id)


@router.delete("/modifier-groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_modifier_group(group_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    await modifiers.delete_group(session, user, group_id)


@router.put("/modifier-groups/{group_id}/products", response_model=ModifierGroupOut)
async def set_modifier_group_products(
    group_id: uuid.UUID, data: GroupProductsIn, user: Edit, session: SessionDep
) -> ModifierGroupOut:
    """Put the group on items, or take it off."""
    return await modifiers.set_products(session, user, group_id, data)


@router.post(
    "/modifier-groups/{group_id}/modifiers", response_model=ModifierOut, status_code=status.HTTP_201_CREATED
)
async def create_modifier(
    group_id: uuid.UUID, data: ModifierIn, user: Edit, session: SessionDep
) -> ModifierOut:
    return await modifiers.save_modifier(session, user, group_id, data)


@router.patch("/modifier-groups/{group_id}/modifiers/{modifier_id}", response_model=ModifierOut)
async def update_modifier(
    group_id: uuid.UUID, modifier_id: uuid.UUID, data: ModifierIn, user: Edit, session: SessionDep
) -> ModifierOut:
    return await modifiers.save_modifier(session, user, group_id, data, modifier_id)


@router.delete("/modifier-groups/{group_id}/modifiers/{modifier_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_modifier(
    group_id: uuid.UUID, modifier_id: uuid.UUID, user: Remove, session: SessionDep
) -> None:
    await modifiers.delete_modifier(session, user, group_id, modifier_id)


# ---------- Products ----------


@router.get("/products", response_model=ProductPage)
async def list_products(
    user: View,
    session: SessionDep,
    search: Annotated[str | None, Query(max_length=100)] = None,
    category_id: uuid.UUID | None = None,
    brand_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    status: service.ProductStatus = "active",
    stock: service.StockStatus = "all",
    label_id: uuid.UUID | None = None,
    modifier_group_id: uuid.UUID | None = None,
    sort: service.ProductSort = "name",
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: PageSizeParam = 50,
) -> ProductPage:
    """Costs (cost_min, cost_max) only for products.edit. Sorting by what sold needs reports.view."""
    if sort in ("sold", "-sold") and not await can(session, user, "reports.view"):
        raise AppError(403, "forbidden", "You don't have permission to do this.")
    return await service.list_products(
        session,
        user,
        show_cost=await can(session, user, "products.edit"),
        search=search,
        category_id=category_id,
        brand_id=brand_id,
        branch_id=branch_id,
        status=status,
        stock=stock,
        label_id=label_id,
        modifier_group_id=modifier_group_id,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/products/counts", response_model=ProductCounts)
async def product_counts(
    user: View,
    session: SessionDep,
    search: Annotated[str | None, Query(max_length=100)] = None,
    category_id: uuid.UUID | None = None,
    brand_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    status: service.ProductStatus = "active",
    label_id: uuid.UUID | None = None,
    modifier_group_id: uuid.UUID | None = None,
) -> ProductCounts:
    """Same filters as the list. Send the one that is picked as the list's `stock` to see those products."""
    return await service.product_counts(
        session,
        user,
        search=search,
        category_id=category_id,
        brand_id=brand_id,
        branch_id=branch_id,
        status=status,
        label_id=label_id,
        modifier_group_id=modifier_group_id,
    )


@router.get("/products/sales", response_model=list[ProductSales])
async def product_sales(
    user: Annotated[User, allowed("reports.view")],
    session: SessionDep,
    ids: Annotated[list[uuid.UUID], Query(min_length=1, max_length=100)],
    branch_id: uuid.UUID | None = None,
) -> list[ProductSales]:
    """Units sold in the last 30 days, at one location or everywhere. Products that sold none are left out."""
    return await sold.recent(session, user, ids, branch_id)


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(data: ProductIn, user: Add, session: SessionDep) -> ProductOut:
    """Needs products.add. Send at least one variant (an item with no options has exactly one)."""
    return await service.create_product(session, user, data)


@router.post("/products/bulk", response_model=BulkResult)
async def bulk(data: BulkAction, user: Edit, session: SessionDep) -> BulkResult:
    """Needs products.edit (and products.delete to delete). Send ids, or match to cover every product the
    list shows with those filters. Archived products with a $0 variant are not put back on sale, and a
    product's only location is not removed (only_location counts those)."""
    if data.action == "delete":
        if not await can(session, user, "products.delete"):
            raise AppError(403, "forbidden", "You don't have permission to do this.")
    return await service.bulk(session, user, data)


@router.get("/products/export")
async def export_products(user: View, session: SessionDep) -> Response:
    """CSV, one row per variant. Costs only for products.edit."""
    show_cost = await can(session, user, "products.edit")
    body = await transfer.export_csv(session, user, show_cost=show_cost)
    return Response(
        content="﻿" + body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="items.csv"'},
    )


@router.post("/products/import", response_model=ImportResult)
async def import_products(data: ImportIn, user: Edit, session: SessionDep) -> ImportResult:
    """Needs products.edit and products.add. Up to 5,000 rows."""
    if not await can(session, user, "products.add"):
        raise AppError(403, "forbidden", "You don't have permission to do this.")
    return await transfer.import_csv(session, user, data.csv, data.branch_id)


@router.get("/products/{product_id}", response_model=ProductOut)
async def get_product(product_id: uuid.UUID, user: View, session: SessionDep) -> ProductOut:
    show_cost = await can(session, user, "products.edit")
    return await service.get_product(session, user, product_id, show_cost=show_cost)


@router.put("/products/{product_id}", response_model=ProductOut)
async def update_product(
    product_id: uuid.UUID, data: ProductIn, user: Edit, session: SessionDep
) -> ProductOut:
    """Needs products.edit. Send the whole item; variants left out are deleted. Stock changes go through
    /inventory/adjust (a variant's stock here only counts when the variant is new)."""
    return await service.update_product(session, user, product_id, data)


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(product_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    await service.delete_product(session, user, product_id)


@router.get("/variants", response_model=list[VariantHit])
async def find_variants(
    user: View,
    session: SessionDep,
    search: Annotated[str, Query(min_length=1, max_length=100)],
    branch_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    on_pos: bool = False,
) -> list[VariantHit]:
    """Exact barcode or SKU first (a scan), then names containing every word.

    A scanned carton, or another barcode of the item, finds the item with `pack` filled in: add
    `pack.units` of it instead of 1. An empty list = no item on sale has it: offer to add the item
    with POST /products (409 barcode_taken = an archived item has this barcode).

    `on_pos=true` leaves out items that are not shown on the POS."""
    return await service.find_variants(
        session, user, search=search, branch_id=branch_id, limit=limit, on_pos=on_pos
    )


@router.put("/variants/{variant_id}/availability", status_code=status.HTTP_204_NO_CONTENT)
async def set_availability(
    variant_id: uuid.UUID, data: AvailabilityIn, user: Edit, session: SessionDep
) -> None:
    """Mark one variant sold out, or for sale again."""
    await service.set_available(session, user, variant_id, data.available)


@router.post("/variants/barcodes", response_model=dict[uuid.UUID, str])
async def make_barcodes(data: BarcodesIn, user: Edit, session: SessionDep) -> dict[uuid.UUID, str]:
    """A new in-store barcode for each variant that has none; the answer holds only those."""
    return await barcodes.give(session, user, data.ids)


@router.get("/variants/prices", response_model=dict[uuid.UUID, Decimal])
async def variant_prices(
    user: View,
    session: SessionDep,
    ids: Annotated[list[uuid.UUID], Query(min_length=1, max_length=200)],
    branch_id: uuid.UUID | None = None,
) -> dict[uuid.UUID, Decimal]:
    """Price of each variant at a location (its price list's price, else the item's own price)."""
    return await service.variant_prices(session, user, ids=ids, branch_id=branch_id)
