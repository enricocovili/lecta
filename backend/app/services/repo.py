"""A course's repository on Forgejo: linking it, and what every repository Lecta writes to needs (docs/REPOSITORY.md).

PDFs go to Git LFS: Forgejo's files API stores a file as an LFS pointer only when the `.gitattributes` already in the
branch says so, so it is committed (alone) before any PDF.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from . import forgejo
from .texttools import slugify

LFS_LINE = "*.pdf filter=lfs diff=lfs merge=lfs -text"
LESSONS_DIR = "lezioni"
COMMITTER_EMAIL = "lecta@noreply.invalid"
_FULL_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")


class RepoError(ValueError):
    pass


def check_full_name(value: str) -> str:
    value = value.strip().strip("/")
    if value.endswith(".git"):
        value = value[:-4]
    if not _FULL_NAME.match(value):
        raise RepoError("Scrivi il repository come proprietario/nome")
    return value


def readme(course_name: str) -> str:
    return (
        f"# {course_name}\n\n"
        "Appunti e slide delle lezioni, inviati da Lecta.\n\n"
        f"Ogni lezione è una cartella di `{LESSONS_DIR}/`: `appunti.md` (gli appunti, slide per slide) e `slide.pdf` "
        "(le slide, con le scritte a mano quando ce ne sono).\n\n"
        f"Per aggiungere una lezione crea una cartella in `{LESSONS_DIR}/` (per esempio `{LESSONS_DIR}/07-titolo/`) con il "
        "PDF delle slide: Lecta la importa come nuova lezione.\n"
    )


def author(username: str) -> dict[str, str]:
    return {"name": username, "email": COMMITTER_EMAIL}


async def ensure_lfs(client: forgejo.Client, full_name: str, repo: dict[str, Any], username: str) -> bool:
    """Make sure the repository keeps PDFs in LFS; True when a commit was needed."""
    branch = repo.get("default_branch") or "main"
    if repo.get("empty"):
        await client.change_files(
            full_name, branch=branch, new_branch=True, message="Lecta: i PDF vanno in Git LFS", author=author(username),
            files=[{"operation": "create", "path": ".gitattributes", "content": (LFS_LINE + "\n").encode()}],
        )
        return True
    current = await client.contents(full_name, ".gitattributes", ref=branch)
    if isinstance(current, dict) and current.get("type") == "file":
        text = base64.b64decode(current.get("content") or "").decode("utf-8", "replace")
        if any(line.split()[:2] == ["*.pdf", "filter=lfs"] for line in text.splitlines() if line.strip()):
            return False
        new = text + ("" if text.endswith("\n") or not text else "\n") + LFS_LINE + "\n"
        op = {"operation": "update", "path": ".gitattributes", "content": new.encode(), "sha": current["sha"]}
    else:
        op = {"operation": "create", "path": ".gitattributes", "content": (LFS_LINE + "\n").encode()}
    await client.change_files(full_name, branch=branch, message="Lecta: i PDF vanno in Git LFS", author=author(username), files=[op])
    return True


async def link_existing(client: forgejo.Client, full_name: str, username: str) -> dict[str, Any]:
    """An existing repository Lecta can write to, made ready for PDFs."""
    full_name = check_full_name(full_name)
    repo = await client.get_repo(full_name)
    if repo is None:
        raise RepoError(f"Il repository {full_name} non esiste o l'account di Lecta non lo vede")
    if not (repo.get("permissions") or {}).get("push"):
        raise RepoError(f"L'account di Lecta non può scrivere in {full_name}: aggiungilo come collaboratore con permesso di scrittura")
    await ensure_lfs(client, repo["full_name"], repo, username)
    return repo


async def create(client: forgejo.Client, name: str, course_name: str, username: str) -> dict[str, Any]:
    """A new private repository for the course: `.gitattributes` first (LFS), then the README."""
    if not re.match(r"^[A-Za-z0-9_.-]{1,100}$", name):
        raise RepoError("Nome del repository non valido (lettere, cifre, - _ .)")
    try:
        repo = await client.create_repo(name, f"Appunti di {course_name} (Lecta)")
    except forgejo.ForgejoError as e:
        if e.status == 409:
            raise RepoError(f"Esiste già un repository {name}: collegalo invece di crearlo") from e
        raise
    full_name = repo["full_name"]
    await ensure_lfs(client, full_name, {**repo, "empty": True}, username)
    await client.change_files(
        full_name, branch=repo.get("default_branch") or "main", message="Lecta: README", author=author(username),
        files=[{"operation": "create", "path": "README.md", "content": readme(course_name).encode()}],
    )
    return repo


# --------------------------------------------------------------------------- sending a lesson


NOTES_FILE = "appunti.md"
PDF_FILE = "slide.pdf"


def lesson_folder(number: int, title: str) -> str:
    return f"{LESSONS_DIR}/{number:02d}-{slugify(title, 50)}"


def has_annotations(pages: list[dict[str, Any]]) -> bool:
    """Something was written on the slides or on a page (strokes or typed text): then the PDF sent is the annotated one."""
    return any(p.get("ink") for p in pages)


def pdf_source(pdf_blob: str | None, pages: list[dict[str, Any]]) -> str | None:
    """What the PDF sent would be made from: the slides as uploaded when nothing is written on them, else the slides with
    the pages in their order and every stroke. None: there is no PDF to send (no slides, nothing written)."""
    if not has_annotations(pages):
        return f"original:{pdf_blob}" if pdf_blob else None
    shape = [[p["kind"], p.get("slide_page"), p.get("ratio"), p.get("ink") or []] for p in pages]
    return "annotated:" + hashlib.sha256(json.dumps([pdf_blob, shape], separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def text_source(text: str) -> str:
    return "text:" + hashlib.sha256(text.encode()).hexdigest()


@dataclass
class Planned:
    key: str  # notes | pdf
    path: str
    source: str
    make: Callable[[], Awaitable[bytes]]  # the content, made only when it is sent


@dataclass
class Outcome:
    status: str  # pushed | unchanged | conflict
    sent: list[dict[str, str]] = field(default_factory=list)  # [{path, action: create|update}]
    conflicts: list[dict[str, str]] = field(default_factory=list)  # [{path, reason}]
    kept: list[str] = field(default_factory=list)  # changed in the repository, unchanged in Lecta: left as they are
    commit: str | None = None
    commit_url: str | None = None


async def plan_push(
    client: forgejo.Client, full_name: str, branch: str, folder: str, stored: dict[str, Any], planned: list[Planned], force: bool
) -> tuple[list[dict[str, Any]], Outcome]:
    """Which files to write, comparing what Lecta has now (`source`) with what it sent last (`stored`) and with what the
    repository has (its blob sha). A file to write that was changed in the repository since Lecta's last commit (or that
    Lecta never wrote) is a conflict unless `force`; a file Lecta didn't change is left alone, whatever the repository did."""
    listing = await client.contents(full_name, folder, ref=branch)
    remote = {e["path"]: e["sha"] for e in listing if e.get("type") == "file"} if isinstance(listing, list) else {}
    ops: list[dict[str, Any]] = []
    out = Outcome(status="unchanged")
    for item in planned:
        before = stored.get(item.key) or {}
        remote_sha = remote.get(item.path)
        ours_changed = before.get("source") != item.source or before.get("path") != item.path
        theirs_changed = remote_sha != before.get("sha") if before.get("path") == item.path else remote_sha is not None
        if not ours_changed:
            if theirs_changed:
                out.kept.append(item.path)
            continue
        if theirs_changed and not force:
            reason = "eliminato nel repository" if remote_sha is None and before.get("sha") else "modificato nel repository"
            if not before.get("sha") or before.get("path") != item.path:
                reason = "già presente nel repository, non scritto da Lecta"
            out.conflicts.append({"path": item.path, "reason": reason})
            continue
        op: dict[str, Any] = {"key": item.key, "item": item, "operation": "update" if remote_sha else "create"}
        if remote_sha:
            op["sha"] = remote_sha
        ops.append(op)
    if out.conflicts:
        out.status = "conflict"
        return [], out
    return ops, out


async def push(
    client: forgejo.Client, *, full_name: str, folder: str, stored: dict[str, Any], planned: list[Planned], title: str, username: str, force: bool
) -> tuple[Outcome, dict[str, Any]]:
    """Send what changed in one commit: the outcome and the new `files` to store."""
    repo = await client.get_repo(full_name)
    if repo is None:
        raise RepoError(f"Il repository {full_name} non esiste più o l'account di Lecta non lo vede")
    if not (repo.get("permissions") or {}).get("push"):
        raise RepoError(f"L'account di Lecta non può scrivere in {full_name}")
    await ensure_lfs(client, full_name, repo, username)
    branch = repo.get("default_branch") or "main"
    ops, out = await plan_push(client, full_name, branch, folder, stored, planned, force)
    if out.status == "conflict" or not ops:
        return out, stored
    files = [{"operation": o["operation"], "path": o["item"].path, "content": await o["item"].make(), **({"sha": o["sha"]} if "sha" in o else {})} for o in ops]
    names = ", ".join(o["item"].path.rsplit("/", 1)[-1] for o in ops)
    res = await client.change_files(full_name, branch=branch, message=f"{title}: {names}", files=files, author=author(username))
    shas = {f["path"]: f["sha"] for f in res.get("files") or [] if f}
    new = {k: v for k, v in stored.items() if k in {p.key for p in planned}}
    for o in ops:
        item = o["item"]
        new[item.key] = {"path": item.path, "source": item.source, "sha": shas.get(item.path)}
        out.sent.append({"path": item.path, "action": o["operation"]})
    out.status = "pushed"
    out.commit = (res.get("commit") or {}).get("sha")
    out.commit_url = (res.get("commit") or {}).get("html_url")
    return out, new


# --------------------------------------------------------------------------- lessons added in the repository


async def ensure_hook(client: forgejo.Client, full_name: str) -> bool:
    """Forgejo tells Lecta about every push (when the connection has a webhook address); True when one was added."""
    target = forgejo.hook_target(client.cfg)
    if not target:
        return False
    for h in await client.hooks(full_name):
        if (h.get("config") or {}).get("url") == target:
            return False
    await client.create_hook(full_name, target, client.cfg.hook_secret)
    return True


def title_from_folder(folder: str) -> str:
    """«07-trasformata-di-fourier» → «Trasformata di fourier»."""
    name = re.sub(r"^\d+[-_ .]*", "", folder.rsplit("/", 1)[-1]) or folder.rsplit("/", 1)[-1]
    name = re.sub(r"[-_]+", " ", name).strip()
    return (name[:1].upper() + name[1:])[:300] or "Lezione"


def made_by_lecta(payload: dict[str, Any]) -> bool:
    """A push whose commits are all Lecta's own (its folders are known once the push returns)."""
    commits = payload.get("commits") or []
    return bool(commits) and all(((c.get("author") or {}).get("email") or "") == COMMITTER_EMAIL for c in commits)


@dataclass
class Found:
    folder: str
    pdf_path: str
    pdf_sha: str
    size: int


async def new_folders(client: forgejo.Client, full_name: str, known: set[str]) -> tuple[list[Found], list[dict[str, str]]]:
    """The lesson folders of the repository that Lecta doesn't know, with their PDF (the first one, by name); and those
    skipped, with why."""
    repo = await client.get_repo(full_name)
    if repo is None:
        raise RepoError(f"Il repository {full_name} non esiste più o l'account di Lecta non lo vede")
    if repo.get("empty"):
        return [], []
    branch = repo.get("default_branch") or "main"
    listing = await client.contents(full_name, LESSONS_DIR, ref=branch)
    if not isinstance(listing, list):
        return [], []
    found, skipped = [], []
    for entry in sorted((e for e in listing if e.get("type") == "dir"), key=lambda e: e["name"]):
        if entry["path"] in known:
            continue
        files = await client.contents(full_name, entry["path"], ref=branch)
        pdfs = sorted((f for f in files or [] if f.get("type") == "file" and f["name"].lower().endswith(".pdf")), key=lambda f: f["name"])
        if not pdfs:
            skipped.append({"folder": entry["path"], "reason": "nessun PDF"})
            continue
        found.append(Found(entry["path"], pdfs[0]["path"], pdfs[0]["sha"], int(pdfs[0].get("size") or 0)))
    return found, skipped
