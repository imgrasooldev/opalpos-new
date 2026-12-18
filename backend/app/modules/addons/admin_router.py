"""SaaS admin: add-on prices, and add-ons per shop."""

import uuid

from fastapi import APIRouter

from app.core.errors import AppError
from app.modules.addons import service
from app.modules.addons.schemas import AddonUpdate, AdminAddonOut, AdminShopAddon, ShopAddonOut
from app.modules.admin.deps import BillingAdmin
from app.modules.auth.deps import SessionDep
from app.modules.business.models import Business

router = APIRouter(prefix="/admin/addons", tags=["saas admin"])


@router.get("", response_model=list[AdminAddonOut])
async def list_addons(_: BillingAdmin, session: SessionDep) -> list[AdminAddonOut]:
    return await service.admin_list(session)


@router.patch("/{code}", response_model=AdminAddonOut)
async def update_addon(
    code: str, data: AddonUpdate, admin: BillingAdmin, session: SessionDep
) -> AdminAddonOut:
    return await service.admin_update(session, admin, code, data)


async def _shop(session: SessionDep, business_id: uuid.UUID) -> Business:
    business = await session.get(Business, business_id)
    if business is None:
        raise AppError(404, "not_found", "Business not found.")
    return business


@router.get("/shops/{business_id}", response_model=list[ShopAddonOut])
async def shop_addons(business_id: uuid.UUID, _: BillingAdmin, session: SessionDep) -> list[ShopAddonOut]:
    return await service.admin_shop(session, await _shop(session, business_id))


@router.put("/shops/{business_id}/{code}", response_model=list[ShopAddonOut])
async def set_shop_addon(
    business_id: uuid.UUID, code: str, data: AdminShopAddon, admin: BillingAdmin, session: SessionDep
) -> list[ShopAddonOut]:
    """Turn an add-on on or off for a shop; free = no charge on its invoices."""
    return await service.admin_set_shop(session, admin, await _shop(session, business_id), code, data)
