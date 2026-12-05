"""Home page data: the courses the user may see (their own; everything for admins and viewers),
each with its state."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import Course
from ..security.access import Access, access, can_write, readable
from ..services import overview
from .courses import usernames

router = APIRouter(dependencies=[Depends(access)])


async def _courses(db: AsyncSession, acc: Access) -> list[dict]:
    states = await overview.course_states(db)
    courses = (await db.execute(select(Course).where(readable(acc.user)).order_by(Course.name))).scalars().all()
    names = await usernames(db)
    return [
        {
            "id": c.id,
            "name": c.name,
            "slug": c.slug,
            "owner_id": c.owner_id,
            "owner": names.get(c.owner_id),
            "can_write": can_write(acc.user, c),
            "updated_at": c.updated_at,
            **{k: v for k, v in states.get(c.id, {}).items() if k != "updated_at"},
        }
        for c in courses
    ]


@router.get("/dashboard")
async def dashboard(acc: Access = Depends(access), db: AsyncSession = Depends(get_db)) -> dict:
    """The courses of the home page, each with its state."""
    return {"courses": await _courses(db, acc)}

