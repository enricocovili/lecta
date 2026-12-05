"""The connection to Forgejo and the courses' repositories (docs/REPOSITORY.md), against an in-memory Forgejo."""

from __future__ import annotations

import uuid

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
    assert view == {"url": "http://forgejo:3000", "public_url": "https://git.example.com", "owner": "", "hook_url": "", "has_token": True}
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


# --------------------------------------------------------------------------- «Invia al repo»


async def lesson_in_repo(admin, fake, title="Trasformata di Fourier", **conn):
    from .test_lessons import new_lesson

    await connect(admin, **conn)
    name = f"segnali-{uuid.uuid4().hex[:8]}"  # the courses of earlier tests stay in the database, linked to theirs
    course, lesson = await new_lesson(admin, title=title, n=2, course_name=name)
    assert (await admin.post(f"/api/courses/{course['id']}/repo", json={"name": name})).status_code == 200
    return course, lesson, fake.repos[f"lecta-bot/{name}"]


async def push(admin, lesson, force=False):
    r = await admin.post(f"/api/lessons/{lesson['id']}/repo/push", json={"force": force})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.asyncio
async def test_push_sends_only_what_changed(admin, fake):
    from .test_lessons import stroke

    _, lesson, repo = await lesson_in_repo(admin, fake)
    folder = "lezioni/01-trasformata-di-fourier"
    st = (await admin.get(f"/api/lessons/{lesson['id']}/repo")).json()
    assert st["folder"] == folder and st["pending"] == ["appunti.md", "slide.pdf"] and st["pushed_at"] is None

    # First time: notes and the slides as uploaded (nothing written on them), the PDF in LFS.
    out = await push(admin, lesson)
    assert out["status"] == "pushed" and out["sent"] == [{"path": f"{folder}/appunti.md", "action": "create"}, {"path": f"{folder}/slide.pdf", "action": "create"}]
    from app.services import blobs

    original = blobs.read_bytes(await _pdf_blob(lesson["id"]))
    assert repo.lfs[f"{folder}/slide.pdf"] == original
    assert repo.files[f"{folder}/slide.pdf"].startswith(b"version https://git-lfs")
    assert repo.commits[-1]["message"] == "Lezione 1 – Trasformata di Fourier: appunti.md, slide.pdf"
    assert repo.commits[-1]["author"]["name"] == "admin"
    assert (await admin.get(f"/api/lessons/{lesson['id']}/repo")).json()["pending"] == []

    # Nothing changed: no commit.
    n = len(repo.commits)
    assert (await push(admin, lesson))["status"] == "unchanged" and len(repo.commits) == n

    # Notes typed: only appunti.md.
    page = lesson["pages"][0]
    await admin.put(f"/api/lessons/{lesson['id']}/pages/{page['id']}", json={"notes": "La trasformata di una gaussiana è una gaussiana."})
    out = await push(admin, lesson)
    assert out["sent"] == [{"path": f"{folder}/appunti.md", "action": "update"}]
    assert "gaussiana" in repo.files[f"{folder}/appunti.md"].decode()

    # Something drawn: the PDF becomes the annotated one (renaming the lesson doesn't move its folder).
    await admin.patch(f"/api/lessons/{lesson['id']}", json={"title": "Fourier"})
    await admin.put(f"/api/lessons/{lesson['id']}/pages/{page['id']}", json={"ink": [stroke()]})
    out = await push(admin, lesson)
    assert out["sent"] == [{"path": f"{folder}/appunti.md", "action": "update"}, {"path": f"{folder}/slide.pdf", "action": "update"}]
    annotated = repo.lfs[f"{folder}/slide.pdf"]
    assert annotated.startswith(b"%PDF") and annotated != original
    assert (await push(admin, lesson))["status"] == "unchanged"


async def _pdf_blob(lesson_id: int) -> str:
    from app.db import SessionLocal
    from app.models import Lesson

    async with SessionLocal() as s:
        return (await s.get(Lesson, lesson_id)).pdf_blob


@pytest.mark.asyncio
async def test_push_warns_before_writing_over_a_change_made_in_the_repo(admin, fake):
    _, lesson, repo = await lesson_in_repo(admin, fake, title="Campionamento")
    folder = "lezioni/01-campionamento"
    await push(admin, lesson)
    # A classmate fixes a typo in the notes on Forgejo.
    fake.commit(repo.full_name, {f"{folder}/appunti.md": b"# Campionamento\n\ncorretto da un compagno\n"})
    page = lesson["pages"][1]
    await admin.put(f"/api/lessons/{lesson['id']}/pages/{page['id']}", json={"notes": "Nyquist"})
    n = len(repo.commits)
    out = await push(admin, lesson)
    assert out["status"] == "conflict" and out["conflicts"] == [{"path": f"{folder}/appunti.md", "reason": "modificato nel repository"}]
    assert len(repo.commits) == n and b"compagno" in repo.files[f"{folder}/appunti.md"]
    # Sent anyway when the user confirms (the classmate's version stays in the history).
    out = await push(admin, lesson, force=True)
    assert out["status"] == "pushed" and b"Nyquist" in repo.files[f"{folder}/appunti.md"]


@pytest.mark.asyncio
async def test_push_leaves_alone_what_lecta_did_not_change(admin, fake):
    _, lesson, repo = await lesson_in_repo(admin, fake, title="Filtri")
    folder = "lezioni/01-filtri"
    await push(admin, lesson)
    fake.commit(repo.full_name, {f"{folder}/appunti.md": b"riscritto da un compagno\n"})
    out = await push(admin, lesson)
    assert out["status"] == "unchanged" and out["kept"] == [f"{folder}/appunti.md"]
    assert repo.files[f"{folder}/appunti.md"] == b"riscritto da un compagno\n"


@pytest.mark.asyncio
async def test_push_does_not_overwrite_files_lecta_never_wrote(admin, fake):
    _, lesson, repo = await lesson_in_repo(admin, fake, title="Modulazione")
    folder = "lezioni/01-modulazione"
    fake.commit(repo.full_name, {f"{folder}/appunti.md": b"di un compagno\n"})
    out = await push(admin, lesson)
    assert out["status"] == "conflict" and out["conflicts"][0]["reason"] == "già presente nel repository, non scritto da Lecta"
    assert repo.files[f"{folder}/appunti.md"] == b"di un compagno\n"


@pytest.mark.asyncio
async def test_push_needs_a_repo_and_the_right_to_change(admin, viewer, fake):
    from .test_lessons import new_lesson

    await connect(admin)
    _, lesson = await new_lesson(admin, title="Senza repo", n=1, course_name="Senza repo")
    assert (await admin.get(f"/api/lessons/{lesson['id']}/repo")).json() == {"repo": None}
    r = await admin.post(f"/api/lessons/{lesson['id']}/repo/push", json={})
    assert r.status_code == 409 and "non ha un repository" in r.json()["detail"]
    assert (await viewer.post(f"/api/lessons/{lesson['id']}/repo/push", json={})).status_code == 403


# --------------------------------------------------------------------------- lessons added in the repository


def classmate_pdf(n=2) -> bytes:
    from .test_lessons import slides_pdf

    return slides_pdf(n)


@pytest.mark.asyncio
async def test_import_makes_lessons_of_new_folders_only(admin, fake):
    _, lesson, repo = await lesson_in_repo(admin, fake, title="Prima lezione")
    await push(admin, lesson)
    course_id = lesson["course_id"]
    fake.commit(repo.full_name, {
        "lezioni/02-convoluzione/Slide Convoluzione.pdf": classmate_pdf(3),
        "lezioni/02-convoluzione/appunti.md": b"# di un compagno\n",
        "lezioni/03-vuota/appunti.md": b"senza pdf\n",
        "lezioni/04-rotta/slide.pdf": b"%PDF-1.4 rotto",
        "README.md": b"altro",
    })
    out = (await admin.post(f"/api/courses/{course_id}/repo/import")).json()
    assert [(l["number"], l["title"], l["folder"]) for l in out["imported"]] == [(2, "Convoluzione", "lezioni/02-convoluzione")]
    assert {s["folder"]: s["reason"] for s in out["skipped"]}.keys() == {"lezioni/03-vuota", "lezioni/04-rotta"}
    new = (await admin.get(f"/api/lessons/{out['imported'][0]['id']}")).json()
    assert new["pdf_pages"] == 3 and len(new["pages"]) == 3 and new["pdf_name"] == "Slide Convoluzione.pdf"
    # Lecta's own lesson wasn't imported back, and importing again finds nothing new.
    assert (await admin.post(f"/api/courses/{course_id}/repo/import")).json()["imported"] == []

    # Sending the imported lesson: its PDF in the repository is untouched while nothing is written on it…
    n = len(repo.commits)
    out = await push(admin, new)
    assert out["status"] == "conflict"  # the classmate's appunti.md is there already
    out = await push(admin, new, force=True)
    assert out["sent"] == [{"path": "lezioni/02-convoluzione/appunti.md", "action": "update"}] and len(repo.commits) == n + 1
    # …and the annotated PDF replaces it, in its place, once something is.
    from .test_lessons import stroke

    await admin.put(f"/api/lessons/{new['id']}/pages/{new['pages'][0]['id']}", json={"ink": [stroke()]})
    out = await push(admin, new)
    assert out["sent"] == [{"path": "lezioni/02-convoluzione/Slide Convoluzione.pdf", "action": "update"}]


def signed(body: bytes, secret: str) -> dict:
    import hashlib
    import hmac

    return {"x-forgejo-signature": hmac.new(secret.encode(), body, hashlib.sha256).hexdigest(), "content-type": "application/json"}


@pytest.mark.asyncio
async def test_webhook_imports_after_a_classmates_push(admin, anon, db, fake):
    import json

    from app.models import Setting

    _, lesson, repo = await lesson_in_repo(admin, fake, title="Hook", hook_url="http://lecta-frontend:4321")
    # Making the repository registered Lecta's webhook, once.
    hooks = fake.hooks[repo.full_name]
    assert [h["config"]["url"] for h in hooks] == ["http://lecta-frontend:4321/api/public/forgejo/hook"]
    await admin.post(f"/api/courses/{lesson['course_id']}/repo/import")
    assert len(fake.hooks[repo.full_name]) == 1
    secret = (await db.get(Setting, forgejo.KEY)).value["hook_secret"]
    assert hooks[0]["config"]["secret"] == secret

    fake.commit(repo.full_name, {"lezioni/09-dal-compagno/slide.pdf": classmate_pdf(1)})
    payload = json.dumps({"repository": {"full_name": repo.full_name.upper()}, "commits": [{"author": {"email": "mario@example.com"}}]}).encode()
    # Unsigned or wrongly signed: as if the route didn't exist.
    assert (await anon.post("/api/public/forgejo/hook", content=payload, headers={"content-type": "application/json"})).status_code == 404
    assert (await anon.post("/api/public/forgejo/hook", content=payload, headers=signed(payload, "wrong"))).status_code == 404
    # Lecta's own pushes are ignored.
    own = json.dumps({"repository": {"full_name": repo.full_name}, "commits": [{"author": {"email": "lecta@noreply.invalid"}}]}).encode()
    assert (await anon.post("/api/public/forgejo/hook", content=own, headers=signed(own, secret))).json() == {"ok": True, "courses": 0}
    r = await anon.post("/api/public/forgejo/hook", content=payload, headers=signed(payload, secret))
    assert r.json() == {"ok": True, "courses": 1}
    titles = [l["title"] for l in (await admin.get(f"/api/lessons?course_id={lesson['course_id']}")).json()]
    assert "Dal compagno" in titles


@pytest.mark.asyncio
async def test_import_needs_a_repo_and_the_right_to_change(admin, viewer, fake):
    _, lesson, _ = await lesson_in_repo(admin, fake, title="Permessi")
    assert (await viewer.post(f"/api/courses/{lesson['course_id']}/repo/import")).status_code == 403
    await admin.delete(f"/api/courses/{lesson['course_id']}/repo")
    assert (await admin.post(f"/api/courses/{lesson['course_id']}/repo/import")).status_code == 409
