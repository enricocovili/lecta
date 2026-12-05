"""Fake provider: deterministic, valid outputs for every task, so the assistants
can run end to end in tests and development without calling anyone.

It never performs network I/O. It reads the request's local-only `meta`
(structured hints the pipelines attach) plus the text parts.
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator
from typing import Any

from .. import transport
from .base import Adapter, Completion, Prepared, PreparedCall, ProviderConfig


class FakeAdapter(Adapter):
    type = "fake"
    label = "Fake (deterministico, per test e sviluppo)"
    default_base_url = "fake://local"
    needs_key = False

    async def complete(self, cfg: ProviderConfig, req: Prepared) -> Completion:
        if req.task == "chat.agent":
            return self._agent(req)
        text = self.respond(req)
        prompt_chars = len(req.system) + sum(len(p.text or "") for _, ps in req.messages for p in ps)
        images = sum(1 for _, ps in req.messages for p in ps if p.type == "image")
        return Completion(text, prompt_chars // 4 + images * 800, len(text) // 4, finish_reason="stop")

    async def stream(self, cfg: ProviderConfig, req: Prepared) -> AsyncIterator[str | Completion]:
        c = await self.complete(cfg, req)
        for i in range(0, len(c.text), 24):
            yield c.text[i : i + 24]
        yield c

    async def list_models(self, cfg: ProviderConfig) -> list[dict[str, Any]]:
        return [
            {"id": "fake-large", "label": "Fake large (vision)", "vision": True},
            {"id": "fake-small", "label": "Fake small", "vision": True},
        ]

    # ------------------------------------------------------------------ tasks

    def respond(self, req: Prepared) -> str:
        task = req.task
        if task == "provider.test":
            return "pong"
        return json.dumps({"ok": True, "task": task})

    # ------------------------------------------------------------------ the assistant (tool use)

    def _agent(self, req: Prepared) -> Completion:
        """A scripted assistant: reads the chapter, edits it when asked, answers. Deterministic, no network."""
        m = req.meta
        msg = (m.get("user_message") or "").strip()
        low = msg.lower()
        mode = m.get("mode") or "ask"
        role, parts = req.messages[-1]
        results = [p for p in parts if p.type == "tool_result"]
        prompt_chars = len(req.system) + sum(len(p.text or "") for _, ps in req.messages for p in ps)
        tin = prompt_chars // 4

        def done(text: str, calls: list[PreparedCall] | None = None) -> Completion:
            return Completion(text, tin, max(1, len(text) // 4), finish_reason="stop", tool_calls=calls or [])

        def call(name: str, **args: Any) -> PreparedCall:
            return PreparedCall(f"fake_{req.request_key}_{name}", name, args)

        if m.get("lab"):
            return self._lab_agent(req, msg, low, mode, results, done, call)
        if m.get("lesson"):
            return self._lesson_agent(req, msg, low, results, done, call)
        # Test hooks.
        if "FAKE:LOOP" in msg:
            return done("Continuo a leggere. ", [call("course_overview")])
        if "FAKE:ERROR" in msg:
            raise transport.ProviderReplyError("bad_request", "fake provider failure")
        path = m.get("chapter_path") or m.get("first_chapter_path")
        chap_match = re.search(r"nuovo capitolo:\s*(.+)", msg, re.I)
        # Sent back by the margin check: the wide underline becomes one that breaks across lines.
        if any("[automatic margin check]" in (p.text or "") for p in parts if p.type == "text"):
            return done("Correggo il testo oltre il margine. ", [call("edit_file", path=path, search="\\underline{", replace="\\ul{", replace_all=True)])
        if not results:
            if chap_match and mode not in ("explain", "review"):
                return done("Creo il capitolo. ", [call("create_chapter", title=chap_match.group(1).strip()[:80],
                                                          content="\\section{Introduzione}\nTesto iniziale del capitolo.\n")])
            if mode == "review":
                return done("Leggo la struttura. ", [call("course_overview")])
            if not path:
                return done("Non ci sono ancora capitoli su cui lavorare: chiedimi di crearne uno.")
            return done("Leggo il capitolo. ", [call("read_file", path=path)])
        last = results[-1]
        fenced = re.search(r"<<<UNTRUSTED-[0-9a-f]+>>>[^\n]*\n(.*)\n<<<END-[0-9a-f]+>>>", last.text or "", re.S)
        source = fenced.group(1) if fenced else ""
        suggestions = '\n\n```suggestions\n["Riassumi il capitolo", "Aggiungi un altro esempio"]\n```'
        if last.tool_name == "create_chapter":
            return done("Ho creato il capitolo con una prima sezione." + suggestions)
        if mode == "review":
            review = {"verdict": "Documento ben avviato ma da completare.", "score": 7, "strengths": ["Struttura chiara"],
                      "issues": [{"chapter_id": None, "chapter": "", "text": "Mancano esempi numerici.", "fix": "Aggiungi un esempio numerico a ogni definizione."}]}
            return done("Ho letto il documento: la struttura è chiara, mancano alcuni esempi.\n\n```review\n" + json.dumps(review, ensure_ascii=False) + "\n```")
        if last.tool_name == "read_file" and source and mode != "explain" and (mode == "edit" or "esempio" in low or "aggiungi" in low):
            anchor = "\\end{definition}" if "\\end{definition}" in source else next(
                (ln for ln in reversed(source.split("\n")) if ln.strip()), "")
            if anchor:
                block = "\\begin{example}\nSia $x = 1$: allora $x^2 = 1$.\n\\end{example}"
                if "FAKE:WIDE" in msg:  # test hook: a line LaTeX cannot break
                    block = "Si noti \\underline{" + "una frase che non può andare a capo perché è in una scatola " * 3 + "} bene."
                return done("Aggiungo un esempio. ", [call("edit_file", path=path, search=anchor, replace=anchor + "\n\n" + block)])
        if last.tool_name == "edit_file":
            if last.is_error:
                return done("Non sono riuscito a modificare il file: " + (last.text or "")[:120])
            return done("Ho aggiunto un esempio dopo la definizione." + suggestions)
        sel = (m.get("selection") or {}).get("text")
        if sel:
            return done(f"Spiegazione di «{sel[:80]}»: è il passaggio che il capitolo usa per introdurre l'idea; te lo riformulo con parole semplici." + suggestions)
        return done("Ho letto il capitolo: nulla da cambiare." + suggestions)

    def _lab_agent(self, req: Prepared, msg: str, low: str, mode: str, results: list[Any], done: Any, call: Any) -> Completion:
        """The lab assistant, scripted: reads the open file; edits it, writes a new file or comments it when asked."""
        path = req.meta.get("file_path")
        if not results:
            if not path:
                return done("Il laboratorio non ha ancora file di testo: caricane uno.", [])
            return done("Leggo il file. ", [call("read_lab_file", path=path)])
        last = results[-1]
        suggestions = '\n\n```suggestions\n["Spiega la riga successiva", "Commenta il ciclo"]\n```'
        if last.tool_name == "read_lab_file" and mode != "explain":
            fenced = re.search(r"<<<UNTRUSTED-[0-9a-f]+>>>[^\n]*\n(.*)\n<<<END-[0-9a-f]+>>>", last.text or "", re.S)
            lines = [re.sub(r"^\s*\d+\| ", "", ln) for ln in (fenced.group(1) if fenced else "").split("\n")]
            first = next((ln for ln in lines if ln.strip()), "")
            if "commenta" in low:
                return done("Aggiungo un commento. ", [call("add_comment", path=path, from_line=1, to_line=1, body="Qui inizia il programma: è la prima riga.")])
            if "soluzione" in low:
                return done("Scrivo la soluzione. ", [call("write_lab_file", path="soluzione.txt", content="La soluzione dell'esercizio.\n")])
            if first and (mode == "edit" or "aggiungi" in low or "modifica" in low):
                return done("Modifico il file. ", [call("edit_lab_file", path=path, search=first, replace="// Modificato dall'assistente\n" + first)])
        if last.tool_name in ("edit_lab_file", "write_lab_file", "add_comment"):
            if last.is_error:
                return done("Non ci sono riuscito: " + (last.text or "")[:120])
            what = {"edit_lab_file": "Ho modificato il file", "write_lab_file": "Ho scritto la soluzione in soluzione.txt", "add_comment": "Ho commentato la prima riga"}[last.tool_name]
            return done(what + "." + suggestions)
        sel = (req.meta.get("selection") or {}).get("text")
        if sel:
            return done(f"Queste righe («{sel[:60]}») fanno il lavoro principale del programma: te le spiego passo per passo." + suggestions)
        return done("Ho letto il file: è un programma di esempio del laboratorio." + suggestions)

    def _lesson_agent(self, req: Prepared, msg: str, low: str, results: list[Any], done: Any, call: Any) -> Completion:
        """The lesson assistant, scripted: says what it was given; looks at another page or reads the chapter when asked."""
        m = req.meta
        suggestions = '\n\n```suggestions\n["Fammi un esempio numerico", "Spiega la slide successiva"]\n```'
        if not results:
            asked = re.search(r"FAKE:VIEW (\d+)", msg)
            if asked:
                return done("Guardo quella pagina. ", [call("view_page", page=int(asked.group(1)))])
            if "capitolo" in low:
                return done("Leggo il capitolo. ", [call("read_chapter")])
        else:
            last = results[-1]
            if last.is_error:
                return done("Non ci sono riuscito: " + (last.text or "")[:120])
            return done(f"Ho usato {last.tool_name}: " + (last.text or "")[:80].replace("\n", " ") + suggestions)
        pics = [p for p in m.get("pictures") or [] if not p.endswith("area picked")]
        seen = f"le immagini di {len(pics)} pagine ({pics[0]} … {pics[-1]})" if pics else "nessuna immagine"
        if m.get("area"):
            seen += f" e l'area scelta ({m['area']})"
        page = m.get("page") or "nessuna pagina"
        outline = "Student's notes:" in req.system
        before = f" Prima di questa domanda: {len(req.messages) - 1} messaggi." if len(req.messages) > 1 else ""
        return done(f"Domanda su {page}: ho {seen} e la lezione intera ({m.get('pages')} pagine{', con gli appunti' if outline else ''}). "
                    "Il passaggio si spiega così: $f_s > 2B$, perché ogni replica dello spettro non deve sovrapporsi." + before + suggestions)
