"""Public store lookups: the store login page and Caddy's check before it gets an HTTPS certificate."""

from fastapi import APIRouter, Response

from app.core.errors import AppError
from app.modules.auth.deps import SessionDep
from app.modules.business import stores
from app.modules.business.schemas import StoreOut

router = APIRouter(prefix="/stores", tags=["stores"])


@router.get("/tls-check", include_in_schema=False)
async def tls_check(domain: str, session: SessionDep) -> Response:
    """Caddy asks this before getting a certificate for a new host: yes only for a real shop."""
    slug = stores.slug_from_host(domain)
    if slug is None or await stores.find_store(session, slug) is None:
        return Response(status_code=404)
    return Response(status_code=200)


@router.get("/{slug}", response_model=StoreOut)
async def store(slug: str, session: SessionDep) -> StoreOut:
    business = await stores.find_store(session, slug)
    if business is None:
        raise AppError(404, "store_not_found", "There is no store at this address.")
    return StoreOut(slug=business.slug, name=business.name)
