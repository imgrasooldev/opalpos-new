import uuid
from typing import Annotated

from fastapi import APIRouter, status

from app.modules.auth.deps import SessionDep
from app.modules.auth.models import User
from app.modules.offers import service
from app.modules.offers.schemas import OfferIn, OfferOut
from app.modules.team.permissions import allowed

router = APIRouter(prefix="/offers", tags=["offers"])

# Like price lists: who may change prices may set discounts.
View = Annotated[User, allowed("products.view")]
Edit = Annotated[User, allowed("products.edit")]
Remove = Annotated[User, allowed("products.delete")]


@router.get("", response_model=list[OfferOut])
async def list_offers(user: View, session: SessionDep) -> list[OfferOut]:
    return await service.list_offers(session, user)


@router.post("", response_model=OfferOut, status_code=status.HTTP_201_CREATED)
async def create_offer(data: OfferIn, user: Edit, session: SessionDep) -> OfferOut:
    return await service.save_offer(session, user, data)


@router.patch("/{offer_id}", response_model=OfferOut)
async def update_offer(offer_id: uuid.UUID, data: OfferIn, user: Edit, session: SessionDep) -> OfferOut:
    return await service.save_offer(session, user, data, offer_id)


@router.delete("/{offer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_offer(offer_id: uuid.UUID, user: Remove, session: SessionDep) -> None:
    await service.delete_offer(session, user, offer_id)
