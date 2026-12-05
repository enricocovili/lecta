"""Job queue API used by the backend (enqueue / cancel / retry / delete).

The queue is the `jobs` table; the worker claims rows with
`SELECT ... FOR UPDATE SKIP LOCKED` and is woken up via LISTEN/NOTIFY.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import notify
from ..models import Job, JobLog, JobStep

CHANNEL = "lecta_jobs"
ACTIVE = ("queued", "running")
FINISHED = ("succeeded", "failed", "cancelled")

# Lower value = picked first.
PRIORITY = {"interactive": 1, "normal": 5, "publish": 3, "index": 8, "maintenance": 9}


async def enqueue(
    db: AsyncSession,
    kind: str,
    payload: dict[str, Any] | None = None,
    *,
    title: str = "",
    priority: int | str = "normal",
    course_id: int | None = None,
    user_id: int | None = None,
    parent_id: int | None = None,
    commit: bool = True,
) -> Job:
    prio = PRIORITY.get(priority, 5) if isinstance(priority, str) else priority
    job = Job(
        kind=kind, title=title or kind, payload=payload or {}, priority=prio, course_id=course_id, user_id=user_id,
        parent_id=parent_id,
    )
    db.add(job)
    await db.flush()
    db.add(JobLog(job_id=job.id, level="info", message=f"queued ({kind})"))
    await notify(db, CHANNEL, str(job.id))
    if commit:
        await db.commit()
    return job


async def request_cancel(db: AsyncSession, job: Job) -> None:
    if job.status == "queued":
        job.status = "cancelled"
        job.finished_at = datetime.now(UTC)
        db.add(JobLog(job_id=job.id, level="warn", message="cancelled"))
    elif job.status == "running":
        job.cancel_requested = True
        db.add(JobLog(job_id=job.id, level="warn", message="cancellation requested"))
    await notify(db, CHANNEL, f"cancel:{job.id}")
    await db.commit()


async def retry(db: AsyncSession, job: Job, *, from_scratch: bool = False) -> None:
    if job.status in ("running",):
        return
    if from_scratch:
        # Steps that wrote into a course stay memoised: redoing them would add the material twice.
        await db.execute(delete(JobStep).where(JobStep.job_id == job.id, JobStep.key.not_like("%:apply:%")))
    job.status = "queued"
    job.error = None
    job.cancel_requested = False
    job.finished_at = None
    db.add(JobLog(job_id=job.id, level="info", message="retry" + (" from scratch" if from_scratch else "")))
    await notify(db, CHANNEL, str(job.id))
    await db.commit()


async def active_count(db: AsyncSession) -> int:
    from sqlalchemy import func

    return (await db.execute(select(func.count()).select_from(Job).where(Job.status.in_(ACTIVE)))).scalar_one()


async def delete_job(db: AsyncSession, job: Job) -> None:
    """Delete a finished job with its logs and steps."""
    await db.execute(delete(Job).where(Job.id == job.id))  # logs and steps cascade
    await db.commit()

