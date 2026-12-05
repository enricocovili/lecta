"""The connection to Forgejo and the courses' repositories (docs/REPOSITORY.md), against an in-memory Forgejo."""

from __future__ import annotations

import pytest
import pytest_asyncio
from app.services import forgejo

from .fake_forgejo import TOKEN, FakeForgejo


@pytest_asyncio.fixture
async def fake(db):
    """A fresh Forgejo, and no connection set up yet."""
    from app.models import Setting
    from sqlalchemy import delete

    await db.execute(delete(Setting).where(Setting.key == forgejo.KEY))
    await db.commit()
    f = FakeForgejo()
    forgejo.transport = f.transport()
    yield f
    forgejo.transport = None


async def connect(admin, **extra) -> None:
    body = {"url": "http://forgejo:3000", "public_url": "https://git.example.com", "owner": "", "token": TOKEN, **extra}
    r = await admin.put("/api/forgejo", json=body)
    assert r.status_code == 200, r.text


# --------------------------------------------------------------------------- the connection


@pytest.mark.asyncio
async def test_token_is_write_only_and_encrypted(admin, db, fake):
    await connect(admin)
    view = (await admin.get("/api/forgejo")).json()
    assert view == {"url": "http://forgejo:3000", "public_url": "https://git.example.com", "owner": "", "has_token": True}
    from app.models import Setting

    stored = (await db.get(Setting, forgejo.KEY)).value
    assert TOKEN not in str(stored) and stored["token_enc"] and stored["hook_secret"]
    # Saving again without a token keeps it; "" removes it.
    await admin.put("/api/forgejo", json={"url": "http://forgejo:3000", "public_url": "", "owner": "appunti"})
    assert (await admin.get("/api/forgejo")).json()["has_token"] is True
    await admin.put("/api/forgejo", json={"url": "http://forgejo:3000", "token": ""})
    assert (await admin.get("/api/forgejo")).json()["has_token"] is False


@pytest.mark.asyncio
async def test_bad_address_is_refused(admin, fake):
    for url in ("ftp://forgejo", "http://user:pw@forgejo", "forgejo:3000", "http://forgejo/?x=1"):
        r = await admin.put("/api/forgejo", json={"url": url})
        assert r.status_code == 422, url


@pytest.mark.asyncio
async def test_connection_test_signs_in(admin, fake):
    r = (await admin.post("/api/forgejo/test")).json()
    assert r["ok"] is False and "non è configurato" in r["error"]
    await connect(admin, token="wrong")
    r = (await admin.post("/api/forgejo/test")).json()
    assert r["ok"] is False and "401" in r["error"]
    await connect(admin)
    assert (await admin.post("/api/forgejo/test")).json() == {"ok": True, "login": "lecta-bot", "version": "17.0.2"}


@pytest.mark.asyncio
async def test_only_admins(editor, viewer, fake):
    for c in (editor, viewer):
        assert (await c.get("/api/forgejo")).status_code == 403
        assert (await c.put("/api/forgejo", json={"url": "http://x"})).status_code == 403


# --------------------------------------------------------------------------- a course's repository


async def new_course(client, name="Teoria dei Segnali") -> dict:
    return (await client.post("/api/courses", json={"name": name, "language": "it"})).json()


@pytest.mark.asyncio
async def test_course_repo_needs_the_connection(admin, fake):
    c = await new_course(admin)
    assert (await admin.get(f"/api/courses/{c['id']}/repo")).json() == {"configured": False, "repo": None, "url": None}
    r = await admin.post(f"/api/courses/{c['id']}/repo", json={"name": "segnali"})
    assert r.status_code == 409 and "non è configurato" in r.json()["detail"]


@pytest.mark.asyncio
async def test_create_repo_keeps_pdfs_in_lfs(admin, fake):
    await connect(admin, owner="appunti")
    c = await new_course(admin)
    r = await admin.post(f"/api/courses/{c['id']}/repo", json={"name": "segnali"})
    assert r.status_code == 200, r.text
    assert r.json() == {"configured": True, "repo": "appunti/segnali", "url": "https://git.example.com/appunti/segnali"}
    repo = fake.repos["appunti/segnali"]
    # .gitattributes alone first, so that a PDF committed afterwards is an LFS pointer.
    assert [c["files"] for c in repo.commits] == [[".gitattributes"], ["README.md"]]
    assert repo.commits[0]["author"]["name"] == "admin"
    fake.commit("appunti/segnali", {"lezioni/01-x/slide.pdf": b"%PDF-1.7 slides"})
    assert repo.files["lezioni/01-x/slide.pdf"].startswith(b"version https://git-lfs")
    # A second repository with the same name, or a second one for the course, is refused.
    c2 = await new_course(admin, "Altro")
    r = await admin.post(f"/api/courses/{c2['id']}/repo", json={"name": "segnali"})
    assert r.status_code == 422 and "Esiste già" in r.json()["detail"]
    assert (await admin.post(f"/api/courses/{c['id']}/repo", json={"name": "altro"})).status_code == 409


@pytest.mark.asyncio
async def test_link_existing_repo(admin, fake):
    await connect(admin)
    c = await new_course(admin)
    url = f"/api/courses/{c['id']}/repo"
    r = await admin.put(url, json={"repo": "mario/segnali"})
    assert r.status_code == 422 and "non esiste" in r.json()["detail"]
    fake.add_repo("mario/segnali", push=False)
    r = await admin.put(url, json={"repo": "mario/segnali"})
    assert r.status_code == 422 and "collaboratore" in r.json()["detail"]
    assert (await admin.put(url, json={"repo": "not a repo"})).status_code == 422
    # A repository with history but no LFS rule gets one appended to its .gitattributes.
    repo = fake.add_repo("mario/segnali")
    fake.commit("mario/segnali", {".gitattributes": b"*.ipynb linguist-vendored", "README.md": b"# ciao\n"})
    r = await admin.put(url, json={"repo": "https://git.example.com/mario/segnali.git".split("git.example.com/")[1]})
    assert r.status_code == 200, r.text
    assert repo.files[".gitattributes"] == b"*.ipynb linguist-vendored\n*.pdf filter=lfs diff=lfs merge=lfs -text\n"
    n = len(repo.commits)
    assert (await admin.put(url, json={"repo": "mario/segnali"})).status_code == 200
    assert len(repo.commits) == n  # already ready: nothing to commit
    # An empty repository gets its first commit.
    empty = fake.add_repo("mario/vuoto")
    assert (await admin.put(url, json={"repo": "mario/vuoto"})).status_code == 200
    assert [c["files"] for c in empty.commits] == [[".gitattributes"]]
    # Unlinking forgets the link; the repository stays.
    assert (await admin.delete(url)).json()["repo"] is None
    assert "mario/vuoto" in fake.repos


@pytest.mark.asyncio
async def test_repo_of_a_course_readers_see_owners_change(admin, editor, viewer, fake):
    await connect(admin)
    c = await new_course(editor)
    url = f"/api/courses/{c['id']}/repo"
    assert (await editor.post(url, json={"name": "segnali"})).status_code == 200
    assert (await viewer.get(url)).json()["repo"] == "lecta-bot/segnali"
    assert (await viewer.delete(url)).status_code == 403
