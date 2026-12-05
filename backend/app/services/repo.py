"""A course's repository on Forgejo: linking it, and what every repository Lecta writes to needs (docs/REPOSITORY.md).

PDFs go to Git LFS: Forgejo's files API stores a file as an LFS pointer only when the `.gitattributes` already in the
branch says so, so it is committed (alone) before any PDF.
"""

from __future__ import annotations

import base64
import re
from typing import Any

from . import forgejo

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
