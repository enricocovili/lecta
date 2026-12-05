"""A course's repository on Forgejo (docs/REPOSITORY.md): reading the link is for whoever reads the course, changing it
for whoever may change the course."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
from dataclasses import asdict
from datetime import datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import config
from ..db import SessionLocal, get_db
from ..models import Course, Lesson, LessonPage, LessonRepo
from ..security.access import Access, private_access
from ..services import blobs, forgejo
from ..services import dispensa as dispensa_svc
from ..services import lessons as ls
from ..services import settings as settings_svc
from ..services import repo as repo_svc

router = APIRouter(dependencies=[Depends(private_access)])


def _error(e: Exception) -> HTTPException:
    if isinstance(e, (repo_svc.RepoError, dispensa_svc.DispensaError)):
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
        await repo_svc.ensure_hook(client, repo["full_name"])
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
        await repo_svc.ensure_hook(client, repo["full_name"])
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


# --------------------------------------------------------------------------- the dispensa


@router.get("/courses/{course_id}/dispensa")
async def get_dispensa(course_id: int, db: AsyncSession = Depends(get_db)) -> dict | None:
    """The course's dispensa as it is now in its repository (latest release, else dispensa/), or null."""
    course = await db.get(Course, course_id)
    cfg = await forgejo.get_config(db)
    if not course.repo or not cfg.ready:
        return None
    try:
        found = await dispensa_svc.find(forgejo.Client(cfg), course.repo)
    except forgejo.ForgejoError as e:
        raise _error(e) from e
    return found.out() if found else None


@router.get("/courses/{course_id}/dispensa.pdf")
async def dispensa_pdf(course_id: int, v: str | None = None, download: bool = False, db: AsyncSession = Depends(get_db)) -> FileResponse:
    """The dispensa's PDF. With `v` (its `id`) a copy Lecta already has is served without asking Forgejo (pdf.js reads
    it in several range requests); otherwise, or when that version is gone, the current one."""
    course = await db.get(Course, course_id)
    path = dispensa_svc.cached(course.id, v) if v else None
    if path is None:
        if not course.repo:
            raise HTTPException(status_code=404, detail="Not Found")
        client = await _client(db)
        try:
            found = await dispensa_svc.find(client, course.repo)
            if found is None:
                raise HTTPException(status_code=404, detail="Not Found")
            path = await dispensa_svc.fetch(client, course.repo, course.id, found)
        except (dispensa_svc.DispensaError, forgejo.ForgejoError) as e:
            raise _error(e) from e
    disposition = "attachment" if download else "inline"
    return FileResponse(
        path, media_type="application/pdf",
        headers={"Content-Disposition": f'{disposition}; filename="dispensa-{course.slug}.pdf"', "Cache-Control": "private, max-age=3600",
                 "Content-Security-Policy": "sandbox; default-src 'none'"},
    )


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
    async with course_lock(course.id):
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


# --------------------------------------------------------------------------- lessons added in the repository

# One import or push at a time per course (one backend process): a webhook arriving while Lecta pushes waits for the
# push to record its folder, so the lesson isn't imported back as a new one.
_locks: dict[int, asyncio.Lock] = {}


def course_lock(course_id: int) -> asyncio.Lock:
    return _locks.setdefault(course_id, asyncio.Lock())


async def _import_pdf(client: forgejo.Client, full_name: str, found: repo_svc.Found, max_bytes: int) -> tuple[str, list[float]]:
    """Download the PDF of a new lesson folder into the blob store: its blob and the ratios of its pages."""
    if found.size > max_bytes:
        raise repo_svc.RepoError("PDF troppo grande")
    data = await client.media(full_name, found.pdf_path)
    if len(data) > max_bytes:
        raise repo_svc.RepoError("PDF troppo grande")
    if not data.startswith(b"%PDF-"):
        raise repo_svc.RepoError("non è un PDF")
    d = config.data_dir / "uploads" / "lessons"
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f"repo-{os.urandom(6).hex()}"
    try:
        tmp.write_bytes(data)
        try:
            ratios = await asyncio.to_thread(ls.pdf_page_ratios, tmp)
        except ValueError as e:
            raise repo_svc.RepoError(str(e)) from e
        return blobs.put_file(tmp, move=True), ratios
    finally:
        tmp.unlink(missing_ok=True)


async def import_new(db: AsyncSession, course: Course) -> dict[str, Any]:
    """Every lesson folder of the course's repository that Lecta doesn't know becomes a lesson with its PDF as slides.
    Lessons Lecta has are never changed by what happens in the repository."""
    client = forgejo.Client(await forgejo.get_config(db))
    async with course_lock(course.id):
        known = set((await db.execute(
            select(LessonRepo.folder).join(Lesson, Lesson.id == LessonRepo.lesson_id).where(Lesson.course_id == course.id, LessonRepo.repo == course.repo)
        )).scalars())
        found, skipped = await repo_svc.new_folders(client, course.repo, known)
        limits = await settings_svc.get_section(db, "uploads")
        imported = []
        for f in found:
            try:
                blob, ratios = await _import_pdf(client, course.repo, f, limits.max_file_mb * 1024 * 1024)
            except repo_svc.RepoError as e:
                skipped.append({"folder": f.folder, "reason": str(e)})
                continue
            number = ((await db.execute(select(func.max(Lesson.number)).where(Lesson.course_id == course.id))).scalar_one_or_none() or 0) + 1
            lesson = Lesson(
                course_id=course.id, number=number, title=repo_svc.title_from_folder(f.folder),
                pdf_blob=blob, pdf_name=f.pdf_path.rsplit("/", 1)[-1][:200], pdf_pages=len(ratios),
            )
            db.add(lesson)
            await db.flush()
            for n, ratio in enumerate(ratios, start=1):
                db.add(LessonPage(lesson_id=lesson.id, position=n, kind="slide", slide_page=n, ratio=ratio))
            # Its PDF is the one in the repository: sending the lesson later writes the notes next to it, and the
            # annotated PDF over it only once something is written on the slides.
            db.add(LessonRepo(
                lesson_id=lesson.id, repo=course.repo, folder=f.folder,
                files={"pdf": {"path": f.pdf_path, "source": f"original:{blob}", "sha": f.pdf_sha}},
            ))
            await db.commit()
            imported.append({"id": lesson.id, "number": number, "title": lesson.title, "folder": f.folder})
        return {"imported": imported, "skipped": skipped}


@router.post("/courses/{course_id}/repo/import")
async def import_lessons(course_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    """«Importa dal repo»: the lessons added to the repository by others (the webhook does the same on every push)."""
    course = await db.get(Course, course_id)
    if not course.repo:
        raise HTTPException(status_code=409, detail="La materia non ha un repository (impostazioni della materia)")
    client = await _client(db)
    try:
        await repo_svc.ensure_hook(client, course.repo)
        return await import_new(db, course)
    except (repo_svc.RepoError, forgejo.ForgejoError) as e:
        raise _error(e) from e


hook_router = APIRouter(prefix="/public")
log = logging.getLogger(__name__)


@hook_router.post("/forgejo/hook")
async def forgejo_hook(request: Request, background: BackgroundTasks, db: AsyncSession = Depends(get_db)) -> dict:
    """Forgejo's push webhook (public, signed with the connection's secret): the courses linked to the repository import
    their new lessons, after the answer. Pushes made by Lecta itself are ignored."""
    body = await request.body()
    cfg = await forgejo.get_config(db)
    signature = request.headers.get("x-forgejo-signature") or request.headers.get("x-gitea-signature") or ""
    expected = hmac.new(cfg.hook_secret.encode(), body, hashlib.sha256).hexdigest() if cfg.hook_secret else ""
    if not expected or not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=404, detail="Not Found")
    try:
        payload = json.loads(body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="bad payload") from e
    full_name = ((payload.get("repository") or {}).get("full_name") or "").lower()
    if not full_name or repo_svc.made_by_lecta(payload):
        return {"ok": True, "courses": 0}
    ids = list((await db.execute(select(Course.id).where(func.lower(Course.repo) == full_name))).scalars())
    for cid in ids:
        background.add_task(_import_in_background, cid)
    return {"ok": True, "courses": len(ids)}


async def _import_in_background(course_id: int) -> None:
    async with SessionLocal() as db:
        course = await db.get(Course, course_id)
        if course is None or not course.repo:
            return
        try:
            out = await import_new(db, course)
            if out["imported"]:
                log.info("repo %s: imported %d lesson(s) into course %s", course.repo, len(out["imported"]), course.id)
            for skipped in out["skipped"]:  # nobody sees the webhook's answer: the log says why a folder isn't a lesson
                log.warning("repo %s: %s not imported: %s", course.repo, skipped["folder"], skipped["reason"])
        except (repo_svc.RepoError, forgejo.ForgejoError) as e:
            log.warning("repo %s: import failed: %s", course.repo, e)
