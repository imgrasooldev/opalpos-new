import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Body, status

from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.models import User
from app.modules.shop_settings import service
from app.modules.shop_settings.schemas import Section, ShopSettingsOut, TaxRateIn, TaxRateOut, TaxRateUpdate
from app.modules.team.permissions import allowed, can

router = APIRouter(tags=["shop settings"])

EditSettings = Annotated[User, allowed("settings.edit")]


@router.get("/settings", response_model=ShopSettingsOut)
async def get_settings(user: CurrentUser, session: SessionDep) -> ShopSettingsOut:
    """Everyone in the shop (the POS needs receipts, payments and the age check).

    Notification emails only for people with settings.edit.
    """
    show = await can(session, user, "settings.edit")
    return await service.get_settings(session, user, with_notifications=show)


@router.put("/settings/{section}", response_model=ShopSettingsOut)
async def save_section(
    section: Section, data: Annotated[dict[str, Any], Body()], user: EditSettings, session: SessionDep
) -> ShopSettingsOut:
    """Needs settings.edit. Replaces the whole section."""
    return await service.save_section(session, user, section, data)


@router.get("/taxes", response_model=list[TaxRateOut])
async def list_taxes(user: CurrentUser, session: SessionDep) -> list[TaxRateOut]:
    return await service.list_taxes(session, user)


@router.post("/taxes", response_model=TaxRateOut, status_code=status.HTTP_201_CREATED)
async def create_tax(data: TaxRateIn, user: EditSettings, session: SessionDep) -> TaxRateOut:
    """Needs settings.edit."""
    return await service.create_tax(session, user, data)


@router.patch("/taxes/{tax_id}", response_model=TaxRateOut)
async def update_tax(
    tax_id: uuid.UUID, data: TaxRateUpdate, user: EditSettings, session: SessionDep
) -> TaxRateOut:
    """Needs settings.edit. Send the whole tax."""
    return await service.update_tax(session, user, tax_id, data)


@router.delete("/taxes/{tax_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tax(tax_id: uuid.UUID, user: EditSettings, session: SessionDep) -> None:
    """Needs settings.edit."""
    await service.delete_tax(session, user, tax_id)
