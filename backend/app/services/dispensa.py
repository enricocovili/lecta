"""A course's dispensa: the PDF compiled from the LaTeX in its repository (docs/REPOSITORY.md, «La dispensa»).

It is the first `.pdf` file of the repository's latest release (made by the `dispensa` workflow on Forgejo Actions) or,
while the repository has no release with a PDF, the first PDF in `dispensa/` on the default branch. Lecta fetches it
with its own token (the repositories are private, and who reads the course may have no Forgejo account) and keeps one
copy per course, named after the version it is: a new version replaces it, the next time it is asked for.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..config import config
from . import forgejo

FOLDER = "dispensa"
MAX_BYTES = 200 * 1024 * 1024  # Forgejo's LFS limit on this server; a PDF larger than that isn't one to show
_SAFE = re.compile(r"[^A-Za-z0-9_.-]")
_PAGES = re.compile(r"\b(\d{1,5}) pagine\b")  # in the release notes the dispensa workflow writes


class DispensaError(ValueError):
    pass


@dataclass
class Dispensa:
    id: str  # what this version is, for the cache and the PDF's address: r<release>-a<file> or b<git blob sha>
    source: str  # release | branch
    version: str  # the release's tag, or the short commit that last changed the file
    title: str  # the release's name, or the file's path
    date: str | None  # when the release was published, or the file committed (ISO)
    size: int
    pages: int | None  # from the release notes («124 pagine»), when they say it
    file: str  # the PDF's name
    url: str  # where it is on Forgejo (the public address)
    _download: str = ""  # the release file's uuid, or the path on the branch

    def out(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if not k.startswith("_")}


def _first_pdf(items: list[dict[str, Any]]) -> dict[str, Any] | None:
    pdfs = sorted((i for i in items if str(i.get("name", "")).lower().endswith(".pdf")), key=lambda i: i["name"])
    return pdfs[0] if pdfs else None


def _pages(notes: str) -> int | None:
    m = _PAGES.search(notes)
    return int(m[1]) if m else None


async def find(client: forgejo.Client, full_name: str) -> Dispensa | None:
    """Where the course's dispensa is now, or None."""
    rel = await client.latest_release(full_name)
    if rel and (asset := _first_pdf(rel.get("assets") or [])):
        return Dispensa(
            id=f"r{rel['id']}-a{asset['id']}", source="release", version=rel.get("tag_name") or "",
            title=rel.get("name") or rel.get("tag_name") or "", date=rel.get("published_at") or rel.get("created_at"),
            size=int(asset.get("size") or 0), pages=_pages(rel.get("body") or ""), file=asset["name"],
            url=client.cfg.link(f"{full_name}/releases/tag/{rel.get('tag_name', '')}"), _download=asset["uuid"],
        )
    listing = await client.contents(full_name, FOLDER)
    item = _first_pdf(listing) if isinstance(listing, list) else None
    if item is None:
        return None
    commit = await client.last_commit(full_name, item["path"])
    sha = (commit or {}).get("sha") or ""
    return Dispensa(
        id=f"b{item['sha']}", source="branch", version=sha[:7], title=item["path"],
        date=((commit or {}).get("commit") or {}).get("author", {}).get("date"), size=int(item.get("size") or 0), pages=None,
        file=item["name"], url=client.cfg.link(f"{full_name}/src/branch/main/{item['path']}"), _download=item["path"],
    )


# --------------------------------------------------------------------------- the copy Lecta keeps

_locks: dict[int, asyncio.Lock] = {}


def _dir() -> Path:
    return config.data_dir / "dispensa"


def cached(course_id: int, dispensa_id: str) -> Path | None:
    """The kept copy of that version of the course's dispensa, if Lecta has it."""
    p = _dir() / f"{course_id}-{_SAFE.sub('_', dispensa_id)}.pdf"
    return p if p.is_file() else None


async def fetch(client: forgejo.Client, full_name: str, course_id: int, d: Dispensa) -> Path:
    """The PDF of `d`, downloaded once per version; the copy of an older version is removed."""
    async with _locks.setdefault(course_id, asyncio.Lock()):
        if (p := cached(course_id, d.id)) is not None:
            return p
        if d.size > MAX_BYTES:
            raise DispensaError("La dispensa è troppo grande per mostrarla")
        if d.source == "release":
            data = await client.attachment(d._download)
        else:
            data = await client.media(full_name, d._download)
        if not data.startswith(b"%PDF-"):
            raise DispensaError(f"{d.file} non è un PDF")
        folder = _dir()
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{course_id}-{_SAFE.sub('_', d.id)}.pdf"
        tmp = target.with_suffix(".part")
        await asyncio.to_thread(tmp.write_bytes, data)
        tmp.replace(target)
        for old in folder.glob(f"{course_id}-*.pdf"):
            if old != target:
                old.unlink(missing_ok=True)
        return target
