"""The connection to Forgejo and the courses' repositories (docs/REPOSITORY.md), against an in-memory Forgejo."""

from __future__ import annotations

import pytest
import pytest_asyncio
from app.services import forgejo

from .fake_forgejo import TOKEN, FakeForgejo


@pytest_asyncio.fixture
async def fake():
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
async def test_bad_address_is_refused(admin):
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
async def test_only_admins(editor, viewer):
    for c in (editor, viewer):
        assert (await c.get("/api/forgejo")).status_code == 403
        assert (await c.put("/api/forgejo", json={"url": "http://x"})).status_code == 403
