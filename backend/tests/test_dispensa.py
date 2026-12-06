"""A course's dispensa (docs/REPOSITORY.md, «La dispensa»): the latest release's PDF, else the one in dispensa/, against
an in-memory Forgejo."""

from __future__ import annotations

import shutil

import pytest
import pytest_asyncio
from app.config import config
from app.services import dispensa

from .test_forgejo import connect, fake, new_course  # noqa: F401  (fake: the fixture)

PDF_BRANCH = b"%PDF-1.7 compilata a mano"
PDF_RELEASE = b"%PDF-1.7 compilata da Actions"


@pytest_asyncio.fixture
async def course(admin, fake):  # noqa: F811
    """A course linked to `appunti/segnali`, whose LaTeX dispensa is in dispensa/; Lecta keeps no copy yet."""
    shutil.rmtree(config.data_dir / "dispensa", ignore_errors=True)
    await connect(admin)
    fake.add_repo("appunti/segnali")
    fake.commit("appunti/segnali", {".gitattributes": b"*.pdf filter=lfs diff=lfs merge=lfs -text\n"})
    fake.commit("appunti/segnali", {"dispensa/main.tex": b"\\documentclass{report}"})
    c = await new_course(admin)
    assert (await admin.put(f"/api/courses/{c['id']}/repo", json={"repo": "appunti/segnali"})).status_code == 200
    return c


def downloads(fake) -> int:  # noqa: F811
    return sum(1 for m, p in fake.calls if m == "GET" and (p.startswith("/attachments/") or "/media/" in p))


@pytest.mark.asyncio
async def test_no_repo_no_dispensa(admin, fake):  # noqa: F811
    c = await new_course(admin)
    r = await admin.get(f"/api/courses/{c['id']}/dispensa")
    assert r.status_code == 200 and r.json() is None
    assert (await admin.get(f"/api/courses/{c['id']}/dispensa.pdf")).status_code == 404


@pytest.mark.asyncio
async def test_repo_without_a_pdf(admin, fake, course):  # noqa: F811
    assert (await admin.get(f"/api/courses/{course['id']}/dispensa")).json() is None
    assert (await admin.get(f"/api/courses/{course['id']}/dispensa.pdf")).status_code == 404
    # A release with no PDF doesn't count either.
    fake.release("appunti/segnali", "v1", {"note.txt": b"ciao"})
    assert (await admin.get(f"/api/courses/{course['id']}/dispensa")).json() is None


@pytest.mark.asyncio
async def test_the_pdf_in_dispensa_until_there_is_a_release(admin, fake, course):  # noqa: F811
    fake.commit("appunti/segnali", {"dispensa/main.pdf": PDF_BRANCH, "dispensa/z-vecchia.pdf": b"%PDF-1.4"}, message="Dispensa")
    d = (await admin.get(f"/api/courses/{course['id']}/dispensa")).json()
    sha = fake.repos["appunti/segnali"].commits[-1]["sha"]
    assert d["source"] == "branch" and d["file"] == "main.pdf" and d["title"] == "dispensa/main.pdf"
    assert d["version"] == sha[:7] and d["date"] == "2026-12-01T09:00:00Z"
    assert d["size"] == len(PDF_BRANCH)  # the real file, not its LFS pointer
    assert d["pages"] is None
    assert d["url"] == "https://git.example.com/appunti/segnali/src/branch/main/dispensa/main.pdf"
    r = await admin.get(f"/api/courses/{course['id']}/dispensa.pdf")
    assert r.status_code == 200 and r.content == PDF_BRANCH
    assert r.headers["content-type"] == "application/pdf" and r.headers["content-disposition"].startswith("inline")
    # With its id, the copy Lecta keeps is served without asking Forgejo again (pdf.js reads it in several requests).
    n = len(fake.calls)
    r = await admin.get(f"/api/courses/{course['id']}/dispensa.pdf", params={"v": d["id"], "download": "1"})
    assert r.content == PDF_BRANCH and len(fake.calls) == n
    assert r.headers["content-disposition"] == f'attachment; filename="dispensa-{course['slug']}.pdf"'


@pytest.mark.asyncio
async def test_the_latest_release_comes_first(admin, fake, course):  # noqa: F811
    fake.commit("appunti/segnali", {"dispensa/main.pdf": PDF_BRANCH})
    old = (await admin.get(f"/api/courses/{course['id']}/dispensa")).json()
    assert (await admin.get(f"/api/courses/{course['id']}/dispensa.pdf")).content == PDF_BRANCH
    fake.release("appunti/segnali", "dispensa-1", {"log.txt": b"ok", "segnali.pdf": PDF_RELEASE, "z.pdf": b"%PDF-z"}, body="Commit abc1234, 124 pagine.")
    fake.release("appunti/segnali", "dispensa-2-prova", {"segnali.pdf": b"%PDF-pre"}, prerelease=True)
    fake.release("appunti/segnali", "dispensa-3-bozza", {"segnali.pdf": b"%PDF-draft"}, draft=True)
    d = (await admin.get(f"/api/courses/{course['id']}/dispensa")).json()
    assert d["source"] == "release" and d["version"] == "dispensa-1" and d["title"] == "Dispensa dispensa-1"
    assert d["file"] == "segnali.pdf" and d["size"] == len(PDF_RELEASE) and d["date"] == "2026-12-01T10:00:00Z"
    assert d["pages"] == 124  # from the notes the workflow writes
    assert d["url"] == "https://git.example.com/appunti/segnali/releases/tag/dispensa-1"
    # The new version is downloaded once and replaces the copy of the older one.
    n = downloads(fake)
    assert (await admin.get(f"/api/courses/{course['id']}/dispensa.pdf")).content == PDF_RELEASE
    assert (await admin.get(f"/api/courses/{course['id']}/dispensa.pdf", params={"v": d["id"]})).content == PDF_RELEASE
    assert downloads(fake) == n + 1
    assert dispensa.cached(course["id"], old["id"]) is None and dispensa.cached(course["id"], d["id"]) is not None
    # The address of the older version (a page left open) gets the current one.
    assert (await admin.get(f"/api/courses/{course['id']}/dispensa.pdf", params={"v": old["id"]})).content == PDF_RELEASE
    assert downloads(fake) == n + 1


@pytest.mark.asyncio
async def test_a_file_that_is_not_a_pdf(admin, fake, course):  # noqa: F811
    fake.release("appunti/segnali", "dispensa-1", {"segnali.pdf": b"<html>login</html>"})
    assert (await admin.get(f"/api/courses/{course['id']}/dispensa")).json()["pages"] is None  # notes without «N pagine»
    r = await admin.get(f"/api/courses/{course['id']}/dispensa.pdf")
    assert r.status_code == 422 and "non è un PDF" in r.json()["detail"]


@pytest.mark.asyncio
async def test_readers_of_the_course_see_it(admin, editor, viewer, fake, course):  # noqa: F811
    fake.release("appunti/segnali", "dispensa-1", {"segnali.pdf": PDF_RELEASE})
    for path in ("dispensa", "dispensa.pdf"):
        assert (await viewer.get(f"/api/courses/{course['id']}/{path}")).status_code == 200
        assert (await editor.get(f"/api/courses/{course['id']}/{path}")).status_code == 404  # not their course


@pytest.mark.asyncio
async def test_forgejo_unreachable(admin, fake, course):  # noqa: F811
    import httpx
    from app.services import forgejo

    def down(request):  # noqa: ANN001
        raise httpx.ConnectError("down")

    forgejo.transport = httpx.MockTransport(down)
    r = await admin.get(f"/api/courses/{course['id']}/dispensa")
    assert r.status_code == 502 and "non raggiungibile" in r.json()["detail"]
