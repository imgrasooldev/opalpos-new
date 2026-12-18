from fastapi import APIRouter

from app.modules.addons import service
from app.modules.addons.schemas import AddonSwitch, ShopAddonOut
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.business.service import get_business

router = APIRouter(prefix="/addons", tags=["add-ons"])


@router.get("", response_model=list[ShopAddonOut])
async def my_addons(user: CurrentUser, session: SessionDep) -> list[ShopAddonOut]:
    """Add-ons OpalPOS offers, with whether this shop has them (everyone: the POS hides what's off)."""
    return await service.shop_addons(session, await get_business(session, user))


@router.put("/{code}", response_model=list[ShopAddonOut])
async def switch(code: str, data: AddonSwitch, user: CurrentUser, session: SessionDep) -> list[ShopAddonOut]:
    """Owner only. On = added to the monthly invoice from the next one."""
    return await service.switch_for_shop(session, user, code, data.on)
