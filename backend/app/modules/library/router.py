"""/library for shops (pick products to add) and /admin/library for SaaS admins (fill it)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.core.sorting import ListPage, PageParam, PageSizeParam, SearchParam, SortParam
from app.modules.admin.audit import audit
from app.modules.admin.deps import CurrentAdmin, SupportAdmin
from app.modules.auth.deps import SessionDep
from app.modules.auth.models import User
from app.modules.catalog.schemas import ImportResult
from app.modules.library import service
from app.modules.library.schemas import (
    Added,
    AddFromLibrary,
    LibraryDelete,
    LibraryFilters,
    LibraryImport,
    LibraryOut,
    LibraryProductIn,
    LibraryRow,
)
from app.modules.team.permissions import allowed

router = APIRouter(prefix="/library", tags=["product library"])
admin_router = APIRouter(prefix="/admin/library", tags=["saas admin"])

Add = Annotated[User, allowed("products.add")]
NameParam = Annotated[str | None, Query(max_length=80)]


@router.get("", response_model=ListPage[LibraryRow])
async def shop_list(
    user: Add,
    session: SessionDep,
    q: SearchParam = None,
    category: NameParam = None,
    brand: NameParam = None,
    hide_added: bool = False,
    sort: SortParam = None,
    page: PageParam = 1,
    page_size: PageSizeParam = 50,
) -> ListPage[LibraryRow]:
    """Ready-made products to add to the shop; `added` marks the ones it has."""
    return await service.list_library(
        session,
        q=q,
        category=category,
        brand=brand,
        sort=sort,
        page=page,
        page_size=page_size,
        shop=user.business_id,
        hide_added=hide_added,
    )


@router.get("/filters", response_model=LibraryFilters)
async def shop_filters(_: Add, session: SessionDep) -> LibraryFilters:
    return await service.filters(session, only_active=True)


@router.post("/add", response_model=Added)
async def add(data: AddFromLibrary, user: Add, session: SessionDep) -> Added:
    """Copies the products into the shop. Stock starts at 0."""
    return await service.add_to_shop(session, user, data)


@admin_router.get("", response_model=ListPage[LibraryRow])
async def admin_list(
    _: CurrentAdmin,
    session: SessionDep,
    q: SearchParam = None,
    category: NameParam = None,
    brand: NameParam = None,
    sort: SortParam = None,
    page: PageParam = 1,
    page_size: PageSizeParam = 50,
) -> ListPage[LibraryRow]:
    return await service.list_library(
        session, q=q, category=category, brand=brand, sort=sort, page=page, page_size=page_size
    )


@admin_router.get("/filters", response_model=LibraryFilters)
async def admin_filters(_: CurrentAdmin, session: SessionDep) -> LibraryFilters:
    return await service.filters(session, only_active=False)


@admin_router.post("", response_model=LibraryOut, status_code=status.HTTP_201_CREATED)
async def create(data: LibraryProductIn, admin: SupportAdmin, session: SessionDep) -> LibraryOut:
    product = await service.save_product(session, data)
    audit(session, admin, "library_added", product.name)
    await session.commit()
    return await service.get_product(session, product.id)


@admin_router.post("/import", response_model=ImportResult)
async def import_file(data: LibraryImport, admin: SupportAdmin, session: SessionDep) -> ImportResult:
    """CSV, one row per variant, up to 20,000 rows."""
    result = await service.import_csv(session, data.csv)
    audit(session, admin, "library_imported", f"{result.created} new, {result.updated} updated")
    await session.commit()
    return result


@admin_router.post("/delete", status_code=status.HTTP_204_NO_CONTENT)
async def delete(data: LibraryDelete, admin: SupportAdmin, session: SessionDep) -> None:
    """Shops that already added them keep their copies."""
    count = await service.delete_products(session, data.ids)
    audit(session, admin, "library_deleted", f"{count} product(s)")
    await session.commit()


@admin_router.get("/{product_id}", response_model=LibraryOut)
async def one(product_id: uuid.UUID, _: CurrentAdmin, session: SessionDep) -> LibraryOut:
    return await service.get_product(session, product_id)


@admin_router.put("/{product_id}", response_model=LibraryOut)
async def update(
    product_id: uuid.UUID, data: LibraryProductIn, admin: SupportAdmin, session: SessionDep
) -> LibraryOut:
    product = await service.save_product(session, data, product_id)
    audit(session, admin, "library_edited", product.name)
    await session.commit()
    return await service.get_product(session, product.id)
