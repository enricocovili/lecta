"""Courses: everyone reads those they may (security/access.py), owners and admins change them."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import Course, Lesson, User
from ..security.access import Access, access, can_write, check, readable
from ..services import overview
from ..services.texttools import slugify

router = APIRouter(dependencies=[Depends(access)])

LANG_PATTERN = r"^[a-z]{2,3}$"


class CourseIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    slug: str | None = Field(None, max_length=120)
    academic_year: str | None = Field(None, max_length=20)
    language: str = Field("it", pattern=LANG_PATTERN)
    tags: list[str] = Field(default_factory=list, max_length=30)
    description: str | None = Field(None, max_length=5000)


class CoursePatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    slug: str | None = Field(None, max_length=120)
    academic_year: str | None = Field(None, max_length=20)
    language: str | None = Field(None, pattern=LANG_PATTERN)
    tags: list[str] | None = Field(None, max_length=30)
    description: str | None = Field(None, max_length=5000)


def course_out(c: Course, acc: Access, owner: str | None) -> dict[str, Any]:
    return {
        "id": c.id,
        "owner_id": c.owner_id,
        "owner": owner,
        "can_write": can_write(acc.user, c),
        "name": c.name,
        "slug": c.slug,
        "academic_year": c.academic_year,
        "language": c.language,
        "tags": c.tags,
        "description": c.description,
        "repo": c.repo,
        "created_at": c.created_at,
        "updated_at": c.updated_at,
    }


async def load_course(db: AsyncSession, course_id: int, acc: Access, *, write: bool | None = None) -> Course:
    """The course, if `acc` may read it (and change it, on an unsafe request or with `write=True`): else 404/403."""
    return check(acc, await db.get(Course, course_id), write=write)


async def usernames(db: AsyncSession) -> dict[int, str]:
    return dict((await db.execute(select(User.id, User.username))).all())


async def unique_course_slug(db: AsyncSession, name: str, wanted: str | None = None) -> str:
    base = slugify(wanted or name)
    slug, i = base, 2
    while (await db.execute(select(Course.id).where(Course.slug == slug))).first():
        slug, i = f"{base}-{i}", i + 1
    return slug


@router.get("/courses")
async def list_courses(acc: Access = Depends(access), db: AsyncSession = Depends(get_db)) -> list[dict]:
    courses = (await db.execute(select(Course).where(readable(acc.user)).order_by(Course.updated_at.desc()))).scalars().all()
    names = await usernames(db)
    # The lesson last written in, per course, among those whose lessons the user may see (decision 136).
    last = {
        r.course_id: {"number": r.number, "title": r.title, "status": r.status}
        for r in (
            await db.execute(
                select(Lesson.course_id, Lesson.number, Lesson.title, Lesson.status)
                .join(Course, Course.id == Lesson.course_id)
                .where(readable(acc.user))
                .distinct(Lesson.course_id)
                .order_by(Lesson.course_id, Lesson.updated_at.desc(), Lesson.id.desc())
            )
        ).all()
    }
    out = []
    for c in courses:
        d = course_out(c, acc, names.get(c.owner_id))
        d["last_lesson"] = last.get(c.id)
        out.append(d)
    return out


@router.post("/courses", status_code=201)
async def create_course(body: CourseIn, acc: Access = Depends(access), db: AsyncSession = Depends(get_db)) -> dict:
    course = Course(
        owner_id=acc.user.id,
        name=body.name,
        slug=await unique_course_slug(db, body.name, body.slug),
        academic_year=body.academic_year,
        language=body.language,
        tags=body.tags,
        description=body.description,
    )
    db.add(course)
    await db.commit()
    return course_out(course, acc, acc.user.username)


@router.get("/courses/{course_id}")
async def get_course(course_id: int, acc: Access = Depends(access), db: AsyncSession = Depends(get_db)) -> dict:
    c = await load_course(db, course_id, acc)
    owner = await db.get(User, c.owner_id)
    return course_out(c, acc, owner.username if owner else None)


@router.patch("/courses/{course_id}")
async def patch_course(course_id: int, body: CoursePatch, acc: Access = Depends(access), db: AsyncSession = Depends(get_db)) -> dict:
    c = await load_course(db, course_id, acc)
    data = body.model_dump(exclude_unset=True)
    if "slug" in data and data["slug"]:
        new_slug = slugify(data["slug"])
        if new_slug != c.slug:
            c.slug = await unique_course_slug(db, new_slug, new_slug)
    for key in ("name", "academic_year", "tags", "description"):
        if key in data:
            setattr(c, key, data[key])
    if data.get("language"):
        c.language = data["language"]
    c.updated_at = datetime.now().astimezone()
    await db.commit()
    return await get_course(course_id, acc, db)


class DeleteIn(BaseModel):
    confirm_slug: str


@router.post("/courses/{course_id}/delete")
async def delete_course(course_id: int, body: DeleteIn, acc: Access = Depends(access), db: AsyncSession = Depends(get_db)) -> dict:
    c = await load_course(db, course_id, acc)
    if body.confirm_slug != c.slug:
        raise HTTPException(status_code=400, detail="Scrivi lo slug della materia per confermare")
    await db.delete(c)
    await db.commit()
    return {"ok": True}


@router.get("/tree")
async def tree(acc: Access = Depends(access), db: AsyncSession = Depends(get_db)) -> list[dict]:
    courses = (await db.execute(select(Course).where(readable(acc.user)).order_by(Course.name))).scalars().all()
    states = await overview.course_states(db)
    names = await usernames(db)
    return [
        {
            "id": c.id,
            "name": c.name,
            "slug": c.slug,
            "owner_id": c.owner_id,
            "owner": names.get(c.owner_id),
            "can_write": can_write(acc.user, c),
            "status": states.get(c.id, {}).get("status", "ok"),
        }
        for c in courses
    ]
