"""Per-course state (ok / wip / working / error), for the admin Home and the sidebar tree.

Everything is derived from existing rows (jobs, lessons); nothing is stored.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Course, Job, Lesson
from . import jobs as jobs_svc

# Internal/maintenance jobs that don't make a course's state.
HIDDEN_KINDS = ("demo.sleep",)


def _first_line(text: str | None, limit: int = 240) -> str | None:
    if not text:
        return None
    line = text.strip().splitlines()[0] if text.strip() else ""
    return line[:limit] or None


def _ts(dt: datetime | None) -> float:
    return dt.timestamp() if dt else 0.0


async def course_states(db: AsyncSession) -> dict[int, dict[str, Any]]:
    """State of every course: {status: ok|wip|working|error, reason, active_job}."""
    courses = (await db.execute(select(Course.id, Course.updated_at))).all()
    out: dict[int, dict[str, Any]] = {
        cid: {"status": "ok", "reason": None, "active_job": None, "updated_at": upd}
        for cid, upd in courses
    }
    if not out:
        return out

    # Active top-level jobs (newest first) and the latest finished one per course.
    jobs = (
        await db.execute(
            select(Job)
            .where(Job.course_id.is_not(None), Job.parent_id.is_(None), Job.kind.not_in(HIDDEN_KINDS))
            .order_by(Job.id.desc())
            .limit(400)
        )
    ).scalars().all()
    last_finished: dict[int, Job] = {}
    for j in jobs:
        st = out.get(j.course_id)  # type: ignore[arg-type]
        if st is None:
            continue
        if j.status in jobs_svc.ACTIVE:
            if st["active_job"] is None:
                st["active_job"] = {"id": j.id, "kind": j.kind, "title": j.title, "status": j.status, "progress": j.progress, "progress_text": j.progress_text}
        elif j.course_id not in last_finished and j.status in ("succeeded", "failed"):
            last_finished[j.course_id] = j  # type: ignore[index]

    # A course with a lecture not yet «Completata» is a work in progress.
    unfinished = set((await db.execute(select(Lesson.course_id).where(Lesson.status != "completed").distinct())).scalars())

    for cid, st in out.items():
        failed = last_finished.get(cid)
        if failed is not None and failed.status == "failed":
            st["status"], st["reason"] = "error", "job"
            st["failed_job"] = {"id": failed.id, "title": failed.title, "error": _first_line(failed.error)}
        elif st["active_job"]:
            st["status"] = "working"
        elif cid in unfinished:
            st["status"], st["reason"] = "wip", "lessons"
    return out
