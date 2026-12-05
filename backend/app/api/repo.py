"""A course's repository on Forgejo (docs/REPOSITORY.md): reading the link is for whoever reads the course, changing it
for whoever may change the course."""

from __future__ import annotations

import asyncio
from dataclasses import asdict
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import Course, Lesson, LessonPage, LessonRepo
from ..security.access import Access, private_access
from ..services import blobs, forgejo
from ..services import lessons as ls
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


# --------------------------------------------------------------------------- sending a lesson


async def _lesson_parts(db: AsyncSession, lesson_id: int) -> tuple[Lesson, Course, LessonRepo | None, list[dict[str, Any]]]:
    lesson = await db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail="Not Found")
    course = await db.get(Course, lesson.course_id)
    state = await db.get(LessonRepo, lesson.id)
    if state is not None and state.repo != course.repo:
        state = None  # sent to another repository: for this one, nothing was sent yet
    rows = (await db.execute(select(LessonPage).where(LessonPage.lesson_id == lesson.id).order_by(LessonPage.position, LessonPage.id))).scalars()
    pages = [{"kind": p.kind, "slide_page": p.slide_page, "ratio": p.ratio, "notes": p.notes, "ink": p.ink} for p in rows]
    return lesson, course, state, pages


def _planned(lesson: Lesson, folder: str, stored: dict[str, Any], pages: list[dict[str, Any]]) -> list[repo_svc.Planned]:
    notes = ls.notes_markdown(lesson.title, pages) or f"# {lesson.title}\n"
    planned = [repo_svc.Planned("notes", f"{folder}/{repo_svc.NOTES_FILE}", repo_svc.text_source(notes), lambda: _const(notes.encode()))]
    source = repo_svc.pdf_source(lesson.pdf_blob, pages)
    if source is not None:
        # A PDF that came from the repository (an imported lesson) keeps its place there.
        path = (stored.get("pdf") or {}).get("path") or f"{folder}/{repo_svc.PDF_FILE}"
        pdf_path = blobs.path_for(lesson.pdf_blob) if lesson.pdf_blob and blobs.exists(lesson.pdf_blob) else None
        if source.startswith("original:"):
            make = lambda: asyncio.to_thread(pdf_path.read_bytes)  # noqa: E731
        else:
            make = lambda: asyncio.to_thread(ls.annotated_pdf, pdf_path, pages)  # noqa: E731
        planned.append(repo_svc.Planned("pdf", path, source, make))
    return planned


async def _const(value: bytes) -> bytes:
    return value


@router.get("/lessons/{lesson_id}/repo")
async def lesson_repo(lesson_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    """Where the lesson goes in its course's repository, when it was last sent, and whether Lecta has changes not sent yet."""
    lesson, course, state, pages = await _lesson_parts(db, lesson_id)
    cfg = await forgejo.get_config(db)
    if not course.repo or not cfg.ready:
        return {"repo": None}
    folder = state.folder if state else repo_svc.lesson_folder(lesson.number, lesson.title)
    stored = state.files if state else {}
    pending = [p.path.rsplit("/", 1)[-1] for p in _planned(lesson, folder, stored, pages) if (stored.get(p.key) or {}).get("source") != p.source]
    return {
        "repo": course.repo, "folder": folder, "url": cfg.link(f"{course.repo}/src/branch/main/{folder}"),
        "pushed_at": state.pushed_at if state else None, "pending": pending,
    }


class PushIn(BaseModel):
    force: bool = False  # write over the files changed in the repository since Lecta's last commit


@router.post("/lessons/{lesson_id}/repo/push")
async def push_lesson(lesson_id: int, body: PushIn, acc: Access = Depends(private_access), db: AsyncSession = Depends(get_db)) -> dict:
    """«Invia al repo»: one commit with the notes and the PDF of the lesson, only those that changed since the last time.
    A file changed in the repository meanwhile is a conflict: nothing is sent, unless `force`."""
    lesson, course, state, pages = await _lesson_parts(db, lesson_id)
    if not course.repo:
        raise HTTPException(status_code=409, detail="La materia non ha un repository (impostazioni della materia)")
    client = await _client(db)
    folder = state.folder if state else repo_svc.lesson_folder(lesson.number, lesson.title)
    stored = state.files if state else {}
    try:
        out, files = await repo_svc.push(
            client, full_name=course.repo, folder=folder, stored=stored, planned=_planned(lesson, folder, stored, pages),
            title=f"Lezione {lesson.number} – {lesson.title}", username=acc.user.username, force=body.force,
        )
    except (repo_svc.RepoError, forgejo.ForgejoError) as e:
        raise _error(e) from e
    if out.status == "pushed":
        row = await db.get(LessonRepo, lesson.id)
        if row is None:
            row = LessonRepo(lesson_id=lesson.id, repo=course.repo, folder=folder)
            db.add(row)
        row.repo, row.folder, row.files = course.repo, folder, files
        row.commit, row.pushed_at, row.pushed_by = out.commit, datetime.now().astimezone(), acc.user.id
        await db.commit()
    cfg = await forgejo.get_config(db)
    return {**asdict(out), "url": cfg.link(f"{course.repo}/src/branch/main/{folder}")}
