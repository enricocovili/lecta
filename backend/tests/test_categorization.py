"""Hybrid retrieval, with embeddings on and with embeddings off (lexical fallback)."""

from __future__ import annotations

import pytest
from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import IndexChunk
from app.pipeline import indexer
from app.services import retrieval, semantic
from app.services import settings as settings_svc

LTI = r"""\chapter{Sistemi LTI}
\section{Risposta all'impulso}
Un sistema lineare tempo-invariante è caratterizzato completamente dalla sua risposta all'impulso $h(t)$.
L'uscita si ottiene come convoluzione tra l'ingresso e la risposta all'impulso: $y = h * x$.
\section{Stabilità}
Il sistema è stabile BIBO se la risposta all'impulso è assolutamente integrabile. La causalità richiede $h(t)=0$ per $t<0$.
"""
FOURIER = r"""\chapter{Trasformata di Fourier}
\section{Spettro}
La trasformata di Fourier rappresenta un segnale nel dominio della frequenza; lo spettro di ampiezza e di fase
descrive il contenuto armonico. La trasformata di un rettangolo è una funzione sinc.
"""
THERMO = r"""\chapter{Termodinamica}
\section{Entropia}
L'entropia di un sistema isolato non diminuisce mai. Il calore scambiato diviso per la temperatura assoluta
definisce la variazione di entropia in una trasformazione reversibile. Il ciclo di Carnot ha il rendimento massimo.
"""
Q_CONV = "Convoluzione e risposta all'impulso: calcolo dell'uscita di un sistema LTI causale e stabile tramite l'integrale di convoluzione."
Q_EN = "Impulse response and convolution: the output of a linear time-invariant system is the input convolved with h."


async def _library(admin):
    """A fresh library (start from no course)."""
    async with SessionLocal() as db:
        await db.execute(text("DELETE FROM courses"))
        await db.commit()
    ids = {}
    c1 = (await admin.post("/api/courses", json={"name": "Teoria dei Segnali", "language": "it", "chapters": ["Sistemi LTI", "Trasformata di Fourier"]})).json()
    c2 = (await admin.post("/api/courses", json={"name": "Fisica Tecnica", "language": "it", "chapters": ["Termodinamica"]})).json()
    for ch, src in zip(c1["chapters"] + c2["chapters"], [LTI, FOURIER, THERMO], strict=True):
        await admin.put(f"/api/courses/{ch['course_id']}/files/content", json={"path": ch["path"], "content": src})
        ids[ch["title"]] = ch["id"]
    ids["Teoria dei Segnali"], ids["Fisica Tecnica"] = c1["id"], c2["id"]
    return ids


async def _all_courses(db) -> list[int]:  # noqa: ANN001
    from app.models import Course

    return list((await db.execute(select(Course.id))).scalars())


@pytest.fixture
async def embeddings_mode(request):
    """Switch embeddings on (benchmarked) or off for the test."""
    on = request.param
    async with SessionLocal() as db:
        await settings_svc.set_section(db, "embeddings", {"model": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2" if on else "off",
                                                          "min_chunks_per_s": 0.1})
    semantic.ALLOW_LOAD = True
    if on:
        res = await indexer.ensure_benchmark(force=True)
        assert res["ok"] and res["chunks_per_s"] > 0 and res["dim"] == 384, res
    yield on


@pytest.mark.parametrize("embeddings_mode", [True, False], ids=["embeddings-on", "embeddings-off"], indirect=True)
async def test_retrieval_in_both_modes(admin, embeddings_mode):
    ids = await _library(admin)
    async with SessionLocal() as db:
        await db.execute(text("DELETE FROM index_state"))
        await db.commit()
    await indexer.index_pending(limit=100)
    async with SessionLocal() as db:
        st = await semantic.status(db)
        assert st["enabled"] is embeddings_mode, st
        embedded = (await db.execute(select(IndexChunk).where(IndexChunk.embedding.is_not(None)))).scalars().all()
        assert bool(embedded) is embeddings_mode
        cands, mode = await retrieval.candidates(db, Q_CONV, title="Convoluzione", course_ids=await _all_courses(db))
        assert mode == ("hybrid" if embeddings_mode else "lexical")
        assert cands[0]["chapter_id"] == ids["Sistemi LTI"], cands[:3]


@pytest.mark.parametrize("embeddings_mode", [True], ids=["embeddings-on"], indirect=True)
async def test_semantic_retrieval_is_cross_lingual_and_incremental(admin, embeddings_mode):
    ids = await _library(admin)
    await indexer.index_pending(limit=100)
    async with SessionLocal() as db:
        cands, mode = await retrieval.candidates(db, Q_EN, title="Impulse response", course_ids=await _all_courses(db))
        assert mode == "hybrid"
        assert cands[0]["chapter_id"] == ids["Sistemi LTI"], cands[:3]  # English query, Italian notes
        before = dict((await db.execute(select(IndexChunk.id, IndexChunk.content_hash).where(IndexChunk.chapter_id == ids["Sistemi LTI"]))).all())
    # Changing one section re-embeds only the chunks that changed.
    detail = (await admin.get("/api/tree")).json()
    course = next(c for c in detail if any(ch["id"] == ids["Sistemi LTI"] for ch in c["chapters"]))
    path = next(ch["path"] for ch in course["chapters"] if ch["id"] == ids["Sistemi LTI"])
    await admin.put(f"/api/courses/{course['id']}/files/content", json={"path": path, "content": LTI.replace("La causalità", "Inoltre la causalità")})
    await indexer.index_pending(limit=100)
    async with SessionLocal() as db:
        after = dict((await db.execute(select(IndexChunk.id, IndexChunk.content_hash).where(IndexChunk.chapter_id == ids["Sistemi LTI"]))).all())
    kept = set(before) & set(after)
    assert kept and len(after) == len(before) and len(kept) < len(after)


@pytest.mark.parametrize("embeddings_mode", [True], ids=["embeddings-on"], indirect=True)
async def test_slow_embeddings_fall_back_to_lexical(admin, embeddings_mode):
    async with SessionLocal() as db:
        await settings_svc.set_section(db, "embeddings", {"min_chunks_per_s": 1e9})
        st = await semantic.status(db)
        assert not st["enabled"] and "too slow" in st["reason"]
        _, mode = await retrieval.candidates(db, Q_CONV, course_ids=await _all_courses(db))
        assert mode == "lexical"
    r = await admin.get("/api/index/status")
    assert r.json()["mode"] == "lexical"
