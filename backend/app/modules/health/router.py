from fastapi import APIRouter
from sqlalchemy import text

from app.modules.auth.deps import SessionDep

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(session: SessionDep) -> dict[str, str]:
    """Used by Docker, Nginx and the deploy pipeline to check the API and database are up."""
    await session.execute(text("SELECT 1"))
    return {"status": "ok"}
