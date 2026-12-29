from typing import Annotated

from fastapi import APIRouter, Header, Query

from app.modules.auth.deps import SessionDep
from app.modules.offline import service, sync
from app.modules.offline.schemas import ItemsIn, ItemsOut, OfflineSalesIn, OfflineSalesOut, RegisterDataOut

router = APIRouter(tags=["offline"])

DeviceToken = Annotated[str | None, Header(alias="X-Register-Token")]


@router.get("/register/offline", response_model=RegisterDataOut)
async def register_data(
    session: SessionDep,
    token: DeviceToken = None,
    version: Annotated[str | None, Query(max_length=40)] = None,
) -> RegisterDataOut:
    """Needs only the device token, so it also works while nobody is logged in. Send the `version` you
    have: `data` is null when nothing changed. `items` lists every item sold here with its version; get
    the new and changed ones from POST /register/offline/items and delete the ones not listed.
    Ask when the app opens, when the internet comes back, and every few minutes."""
    return await service.register_data(session, token, version)


@router.post("/register/offline/items", response_model=ItemsOut)
async def register_items(data: ItemsIn, session: SessionDep, token: DeviceToken = None) -> ItemsOut:
    """Up to 200 items at a time, with prices at this location. No costs and no stock counts. An id that
    isn't sold here any more is left out."""
    return await service.register_items(session, token, data.ids)


@router.post("/register/offline/sales", response_model=OfflineSalesOut)
async def save_sales(data: OfflineSalesIn, session: SessionDep, token: DeviceToken = None) -> OfflineSalesOut:
    """Up to 50 finished cash sales at a time, oldest first. Needs only the device token. Each sale gets its
    own answer: take `saved` and `already` out of the queue, send `retry` again, keep `refused` and show it.
    It is safe to send a sale again when the answer didn't arrive. A changed price or no stock never refuses
    a sale; the owner sees a note on it. Card, returns, reward points and customers need the internet."""
    return await sync.save_sales(session, token, data.sales)
