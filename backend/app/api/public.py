"""What anybody may read without signing in: the app's name (the pages' titles). Shared lessons are in `shared.py`."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..services import settings as settings_svc

router = APIRouter(prefix="/public")


@router.get("/site")
async def site(db: AsyncSession = Depends(get_db)) -> dict:
    s = await settings_svc.get_section(db, "site")
    return {"title": s.title}
