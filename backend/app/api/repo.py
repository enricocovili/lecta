"""A course's repository on Forgejo (docs/REPOSITORY.md): reading the link is for whoever reads the course, changing it
for whoever may change the course."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import Course
from ..security.access import Access, private_access
from ..services import forgejo
from ..services import repo as repo_svc

router = APIRouter(dependencies=[Depends(private_access)])


def _error(e: Exception) -> HTTPException:
    if isinstance(e, repo_svc.RepoError):
        return HTTPException(status_code=422, detail=str(e))
    return HTTPException(status_code=502, detail=str(e))  # Forgejo said no, or couldn't be reached


async def _client(db: AsyncSession) -> forgejo.Client:
    try:
        return forgejo.Client(await forgejo.get_config(db))
    except forgejo.ForgejoError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


async def repo_out(db: AsyncSession, course: Course) -> dict[str, Any]:
    cfg = await forgejo.get_config(db)
    return {"configured": cfg.ready, "repo": course.repo, "url": cfg.link(course.repo) if course.repo else None}


class LinkIn(BaseModel):
    repo: str = Field(min_length=3, max_length=200)  # owner/name


class CreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


@router.get("/courses/{course_id}/repo")
async def get_repo(course_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    return await repo_out(db, await db.get(Course, course_id))


@router.put("/courses/{course_id}/repo")
async def link_repo(course_id: int, body: LinkIn, acc: Access = Depends(private_access), db: AsyncSession = Depends(get_db)) -> dict:
    """Link an existing repository (Lecta's account must be able to write to it)."""
    course = await db.get(Course, course_id)
    client = await _client(db)
    try:
        repo = await repo_svc.link_existing(client, body.repo, acc.user.username)
    except (repo_svc.RepoError, forgejo.ForgejoError) as e:
        raise _error(e) from e
    course.repo = repo["full_name"]
    course.updated_at = datetime.now().astimezone()
    await db.commit()
    return await repo_out(db, course)


@router.post("/courses/{course_id}/repo")
async def create_repo(course_id: int, body: CreateIn, acc: Access = Depends(private_access), db: AsyncSession = Depends(get_db)) -> dict:
    """A new private repository for the course, linked to it."""
    course = await db.get(Course, course_id)
    if course.repo:
        raise HTTPException(status_code=409, detail="La materia ha già un repository")
    client = await _client(db)
    try:
        repo = await repo_svc.create(client, body.name.strip(), course.name, acc.user.username)
    except (repo_svc.RepoError, forgejo.ForgejoError) as e:
        raise _error(e) from e
    course.repo = repo["full_name"]
    course.updated_at = datetime.now().astimezone()
    await db.commit()
    return await repo_out(db, course)


@router.delete("/courses/{course_id}/repo")
async def unlink_repo(course_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    """Forget the link (the repository stays on Forgejo)."""
    course = await db.get(Course, course_id)
    course.repo = None
    course.updated_at = datetime.now().astimezone()
    await db.commit()
    return await repo_out(db, course)
