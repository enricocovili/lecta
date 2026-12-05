"""Per-course state (ok / wip), for the admin Home and the sidebar tree.

Derived from the lessons; nothing is stored.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Course, Lesson


async def course_states(db: AsyncSession) -> dict[int, dict[str, Any]]:
    """State of every course: {status: ok|wip, reason}; a course with a lecture not yet «Completata» is a work in progress."""
    courses = (await db.execute(select(Course.id, Course.updated_at))).all()
    unfinished = set((await db.execute(select(Lesson.course_id).where(Lesson.status != "completed").distinct())).scalars())
    out: dict[int, dict[str, Any]] = {}
    for cid, upd in courses:
        wip = cid in unfinished
        out[cid] = {"status": "wip" if wip else "ok", "reason": "lessons" if wip else None, "updated_at": upd}
    return out
