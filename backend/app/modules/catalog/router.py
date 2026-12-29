import uuid
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.core.errors import AppError
from app.core.sorting import PageSizeParam
from app.modules.auth.deps import SessionDep
from app.modules.auth.models import User
from app.modules.catalog import service, transfer
from app.modules.catalog.models import Brand, Category, ItemOption, PriceList, Unit
from app.modules.catalog.schemas import (
    BrandIn,
    BrandOut,
    BulkAction,
    BulkResult,
    CategoryIn,
    CategoryOut,
    ImportIn,
    ImportResult,
    OptionIn,
    OptionOut,
    PriceListIn,
    PriceListOut,
    ProductIn,
    ProductOut,
    ProductPage,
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


@router.delete("/price-lists/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_price_list(item_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    await service.delete_row(session, user, PriceList, item_id)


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
    sort: service.ProductSort = "name",
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: PageSizeParam = 50,
) -> ProductPage:
    return await service.list_products(
        session,
        user,
        search=search,
        category_id=category_id,
        brand_id=brand_id,
        branch_id=branch_id,
        status=status,
        stock=stock,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(data: ProductIn, user: Add, session: SessionDep) -> ProductOut:
    """Needs products.add. Send at least one variant (an item with no options has exactly one)."""
    return await service.create_product(session, user, data)


@router.post("/products/bulk", response_model=BulkResult)
async def bulk(data: BulkAction, user: Edit, session: SessionDep) -> BulkResult:
    """Needs products.edit (and products.delete to delete). Send ids, or match to cover every product the
    list shows with those filters. Archived products with a $0 variant are not put back on sale."""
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
) -> list[VariantHit]:
    """Exact barcode or SKU first (a scan), then names containing every word."""
    return await service.find_variants(session, user, search=search, branch_id=branch_id, limit=limit)


@router.get("/variants/prices", response_model=dict[uuid.UUID, Decimal])
async def variant_prices(
    user: View,
    session: SessionDep,
    ids: Annotated[list[uuid.UUID], Query(min_length=1, max_length=200)],
    branch_id: uuid.UUID | None = None,
) -> dict[uuid.UUID, Decimal]:
    """Price of each variant at a location (its price list's price, else the item's own price)."""
    return await service.variant_prices(session, user, ids=ids, branch_id=branch_id)
