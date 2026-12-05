"""Search over the courses the user may read: their names, their lessons' titles and the notes typed on the pages."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import Course, Lesson, LessonPage
from ..security.access import Access, access, readable

router = APIRouter(dependencies=[Depends(access)])

SNIPPET = 80  # characters of notes on each side of the match


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _snippet(text: str, q: str) -> str:
    """The notes around the first match, the match between << and >> (as the search pages show it)."""
    i = text.lower().find(q.lower())
    if i < 0:
        return text[: 2 * SNIPPET]
    a, b = max(0, i - SNIPPET), i + len(q) + SNIPPET
    return ("…" if a else "") + text[a:i] + "<<" + text[i : i + len(q)] + ">>" + text[i + len(q) : b] + ("…" if b < len(text) else "")


@router.get("/search")
async def search(q: str = Query(min_length=1, max_length=200), acc: Access = Depends(access), db: AsyncSession = Depends(get_db)) -> dict:
    q = q.strip()
    courses = {c.id: c for c in (await db.execute(select(Course).where(readable(acc.user)))).scalars()}
    titles: list[dict] = [{"type": "course", "id": c.id, "title": c.name} for c in courses.values() if q.lower() in c.name.lower()]
    lessons = (
        await db.execute(
            select(Lesson).where(Lesson.course_id.in_(list(courses)), Lesson.title.ilike(_like(q))).order_by(Lesson.course_id, Lesson.number).limit(50)
        )
    ).scalars()
    titles += [
        {"type": "lesson", "id": l.id, "course_id": l.course_id, "number": l.number, "title": l.title, "course_name": courses[l.course_id].name}
        for l in lessons
    ]
    rows = await db.execute(
        select(LessonPage.position, LessonPage.notes, Lesson.id, Lesson.course_id, Lesson.number, Lesson.title)
        .join(Lesson, Lesson.id == LessonPage.lesson_id)
        .where(Lesson.course_id.in_(list(courses)), LessonPage.notes.ilike(_like(q)))
        .order_by(Lesson.updated_at.desc(), LessonPage.position)
        .limit(100)
    )
    notes = [
        {"course_id": course_id, "course_name": courses[course_id].name, "lesson_id": lesson_id, "number": number, "title": title,
         "page": position, "snippet": _snippet(text, q)}
        for position, text, lesson_id, course_id, number, title in rows.all()
    ]
    return {"titles": titles[:50], "notes": notes}
