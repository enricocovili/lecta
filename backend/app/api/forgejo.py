"""The connection to Forgejo (Settings → Repository Git): admins only. The token is write-only."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..security.auth import require_admin
from ..services import forgejo

router = APIRouter(dependencies=[Depends(require_admin)])


class ForgejoIn(BaseModel):
    url: str = Field("", max_length=500)
    public_url: str = Field("", max_length=500)
    owner: str = Field("", max_length=100)
    token: str | None = Field(None, max_length=500)  # None: keep the stored one; "": remove it
    hook_url: str = Field("", max_length=500)


@router.get("/forgejo")
async def get_forgejo(db: AsyncSession = Depends(get_db)) -> dict:
    return forgejo.public_view(await forgejo.get_config(db))


@router.put("/forgejo")
async def put_forgejo(body: ForgejoIn, db: AsyncSession = Depends(get_db)) -> dict:
    try:
        cfg = await forgejo.save_config(db, url=body.url, public_url=body.public_url, owner=body.owner, token=body.token, hook_url=body.hook_url)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return forgejo.public_view(cfg)


@router.post("/forgejo/test")
async def test_forgejo(db: AsyncSession = Depends(get_db)) -> dict:
    """Signs in with the stored token: who Lecta writes as, and Forgejo's version."""
    try:
        client = forgejo.Client(await forgejo.get_config(db))
        me = await client.me()
        return {"ok": True, "login": me.get("login"), "version": await client.version()}
    except forgejo.ForgejoError as e:
        return {"ok": False, "error": str(e)}
