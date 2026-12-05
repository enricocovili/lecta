"""Settings sections (everything configurable from the web UI)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..security.auth import require_admin
from ..services import settings as settings_svc

router = APIRouter(dependencies=[Depends(require_admin)])


@router.get("/settings")
async def all_settings(db: AsyncSession = Depends(get_db)) -> dict:
    out = await settings_svc.all_sections(db)
    out["roles_meta"] = {"roles": list(settings_svc.ROLES), "labels": settings_svc.ROLE_LABELS}
    return out


@router.get("/settings/{section}")
async def get_settings(section: str, db: AsyncSession = Depends(get_db)) -> dict:
    if section not in settings_svc.SECTIONS:
        raise HTTPException(status_code=404, detail="Not Found")
    return (await settings_svc.get_section(db, section)).model_dump(mode="json")


@router.put("/settings/{section}")
async def put_settings(section: str, value: dict[str, Any] = Body(...), db: AsyncSession = Depends(get_db)) -> dict:
    if section not in settings_svc.SECTIONS:
        raise HTTPException(status_code=404, detail="Not Found")
    if section == "roles":
        from ..egress import gate

        await gate.validate_role_settings(db, value)
    try:
        saved = await settings_svc.set_section(db, section, value)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=e.errors(include_url=False)) from e
    return saved.model_dump(mode="json")
