"""The turn of an assistant: what the lesson's, the lab's and the course's assistants share.

A turn runs in the background (it survives the browser closing): the model is asked, the tools it calls are run, its text
and tool activity stream to the UI as events, and the reply is saved. Each assistant makes the `Bench` its turn works with
(prompt, conversation, tools, what to do at the end) and hands it to `drive`.
"""

from __future__ import annotations

import asyncio
import difflib
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import SessionLocal
from ..egress import gate
from ..egress.schemas import EgressRequest, EgressResult, Message, Part
from ..models import ChatMessage
from .tooling import ToolResult

log = logging.getLogger("lecta.agent")

HISTORY = 10
KEEP_FINISHED_S = 600
MAX_HISTORY_CHARS = 12_000
PRUNE_AFTER_CHARS = 400_000
RETRY_KINDS = ("rate_limit", "timeout", "network", "provider_error")
_SUGGEST_RE = re.compile(r"```suggestions\s*(.*?)```", re.S)
_REVIEW_RE = re.compile(r"```review\s*(.*?)```", re.S)


# --------------------------------------------------------------------------- live turns


@dataclass
class Turn:
    """A running (or just finished) turn: its events are kept so a reconnecting browser can replay them."""

    reply_id: int
    session_id: int
    course_id: int
    lab_id: int | None = None  # a turn of a lab's assistant (lab_agent.py)
    lesson_id: int | None = None  # a turn of a lesson's assistant (lesson_agent.py)
    events: list[tuple[int, str, dict[str, Any]]] = field(default_factory=list)
    finished: bool = False
    finished_at: float = 0.0
    cancel: bool = False
    cond: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: asyncio.Task | None = None

    async def emit(self, event: str, data: dict[str, Any]) -> None:
        async with self.cond:
            self.events.append((len(self.events) + 1, event, data))
            self.cond.notify_all()

    async def finish(self) -> None:
        async with self.cond:
            self.finished, self.finished_at = True, time.monotonic()
            self.cond.notify_all()


RUNS: dict[int, Turn] = {}


def purge() -> None:
    now = time.monotonic()
    for rid in [r for r, t in RUNS.items() if t.finished and now - t.finished_at > KEEP_FINISHED_S]:
        RUNS.pop(rid, None)



async def stream_events(turn: Turn, after: int = 0):
    """Yield (seq, event, data) from `after`, then live, until the turn ends."""
    i = after
    while True:
        async with turn.cond:
            await turn.cond.wait_for(lambda: i < len(turn.events) or turn.finished)
            batch = turn.events[i:]
            finished = turn.finished
        for item in batch:
            yield item
        i += len(batch)
        if finished and not batch:
            return


# --------------------------------------------------------------------------- output shape


def strip_blocks(text: str) -> str:
    return _REVIEW_RE.sub("", _SUGGEST_RE.sub("", text)).strip()


def parse_suggestions(text: str) -> list[str]:
    m = _SUGGEST_RE.search(text)
    if not m:
        return []
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return []
    return [str(s).strip()[:160] for s in data if str(s).strip()][:4] if isinstance(data, list) else []


def parse_review(text: str) -> dict[str, Any] | None:
    m = _REVIEW_RE.search(text)
    if not m:
        return None
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    score = data.get("score")
    issues = []
    for it in data.get("issues") or []:
        if isinstance(it, dict) and str(it.get("text") or "").strip():
            issues.append({"chapter": str(it.get("chapter") or "")[:200], "chapter_id": it.get("chapter_id") if isinstance(it.get("chapter_id"), int) else None,
                           "text": str(it["text"])[:600], "fix": str(it.get("fix") or it["text"])[:600]})
    return {
        "verdict": str(data.get("verdict") or "")[:600],
        "score": int(score) if isinstance(score, int | float) and 0 <= score <= 10 else None,
        "strengths": [str(s)[:300] for s in (data.get("strengths") or []) if str(s).strip()][:8],
        "issues": issues[:20],
    }


def message_out(m: ChatMessage) -> dict[str, Any]:
    change = None
    if m.change:
        change = {k: v for k, v in m.change.items() if k not in ("pre", "post")}
    return {
        "id": m.id, "role": m.role, "content": m.content if m.role == "user" else strip_blocks(m.content), "status": m.status,
        "scope": m.scope, "steps": m.steps or [], "change": change, "suggestions": m.suggestions or [], "review": m.review,
        "reply_to": m.reply_to, "error": m.error, "tokens_in": m.tokens_in, "tokens_out": m.tokens_out, "cost_usd": m.cost_usd,
        "created_at": m.created_at,
    }


def diff(old: list[str], new: list[str]) -> tuple[int, int, list[dict[str, int]]]:
    sm = difflib.SequenceMatcher(None, old, new, autojunk=len(old) + len(new) > 6000)
    added = removed = 0
    hunks: list[dict[str, int]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        added += j2 - j1
        removed += i2 - i1
        hunks.append({"from_line": j1 + 1, "to_line": max(j1 + 1, j2)})
    return added, removed, hunks[:50]


async def history(db: AsyncSession, session_id: int, before_id: int) -> list[Message]:
    rows = (
        await db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id, ChatMessage.id < before_id, ChatMessage.status.in_(("sent", "done", "cancelled")))
            .order_by(ChatMessage.id.desc())
            .limit(HISTORY)
        )
    ).scalars().all()
    out: list[Message] = []
    for h in reversed(rows):
        if h.role == "user":
            out.append(Message(role="user", parts=[Part(type="text", text=h.content[:MAX_HISTORY_CHARS])]))
            continue
        text = strip_blocks(h.content)[:MAX_HISTORY_CHARS]
        ch = h.change or {}
        if ch.get("files"):
            what = ", ".join(f"{f['path']} ({f['op']})" for f in ch["files"][:8])
            text += f"\n[Modifiche fatte in quel turno ({'annullate dall’utente' if ch.get('status') == 'undone' else 'applicate'}): {what}]"
        if text.strip():
            out.append(Message(role="assistant", parts=[Part(type="text", text=text)]))
    merged: list[Message] = []
    for m in out:
        if merged and merged[-1].role == m.role:
            merged[-1] = Message(role=m.role, parts=merged[-1].parts + m.parts)
        else:
            merged.append(m)
    while merged and merged[0].role != "user":
        merged.pop(0)
    return merged


def prune(messages: list[Message]) -> None:
    """Keep the transcript bounded: old tool results shrink to their first lines."""
    total = sum(len(p.text or "") for m in messages for p in m.parts if p.type == "tool_result")
    if total <= PRUNE_AFTER_CHARS:
        return
    for m in messages[:-4]:
        for p in m.parts:
            if p.type == "tool_result" and len(p.text or "") > 800:
                p.text = (p.text or "")[:600] + "\n… [risultato accorciato: rileggi il file se ti serve]"



# --------------------------------------------------------------------------- the loop


async def save(reply_id: int, **fields: Any) -> None:
    async with SessionLocal() as db:
        r = await db.get(ChatMessage, reply_id)
        if r is None:
            return
        for k, v in fields.items():
            setattr(r, k, v)
        await db.commit()


@dataclass
class Bench:
    """What a turn works with: the prompt and the conversation so far, the tools and how to run them, and what to do at the end.
    Each assistant makes one in its `_prepare` (agent.py, lab_agent.py, lesson_agent.py); `drive` runs the turn on it."""

    system: str
    messages: list[Message]
    meta: dict[str, Any]
    mode: str
    specs: list[Any]
    run_tool: Any  # async (name, args) -> ToolResult
    label_for: Any  # (name, args) -> str
    gctx: gate.GateContext
    max_steps: int
    max_tokens: int
    # async () -> None, after the reply is saved
    on_changed: Any = None
    # async () -> str | None, when the model wants to end its answer: what it still has to fix (it is sent back to it)
    check: Any = None


MAX_CHECKS = 2  # times a turn is sent back to fix what it wrote past the margin


async def drive(turn: Turn, prepare: Any) -> None:
    """Run a turn: ask the model, run the tools it calls, stream text and activity, save the reply, until it answers."""
    reply_id = turn.reply_id
    text_total = ""
    steps: list[dict[str, Any]] = []
    tokens_in = tokens_out = 0
    cost = 0.0
    try:
        bench: Bench = await prepare()
        messages, meta, mode, max_steps = bench.messages, bench.meta, bench.mode, bench.max_steps
        finished_cleanly = False
        checks = 0

        for step in range(max_steps):
            if turn.cancel:
                break
            prune(messages)
            req = EgressRequest(role="chat", task="chat.agent", request_key=f"agent:{reply_id}:{step}", system=bench.system, messages=list(messages),
                                max_tokens=bench.max_tokens, temperature=0.3, tools=bench.specs, meta={**meta, "step": step})
            step_text, result = "", None
            sep = "\n\n" if text_total.strip() and not text_total.endswith("\n\n") else ""
            for attempt in range(3):
                step_text, result = "", None
                try:
                    stream = await gate.stream(req, bench.gctx)
                    async for chunk in stream:
                        if isinstance(chunk, EgressResult):
                            result = chunk
                        else:
                            if not step_text and sep and chunk.strip():
                                await turn.emit("text", {"delta": sep})
                            step_text += chunk
                            await turn.emit("text", {"delta": chunk})
                            if turn.cancel:
                                break
                    break
                except gate.GateSendError as e:
                    if e.kind in RETRY_KINDS and attempt < 2 and not step_text:
                        await asyncio.sleep(2 * (attempt + 1))
                        continue
                    raise
            if result is None:
                break  # cancelled while streaming
            tokens_in += result.usage.tokens_in
            tokens_out += result.usage.tokens_out
            cost += result.cost_usd
            if step_text.strip():
                text_total += sep + step_text
            calls = result.tool_calls
            if not calls:
                if not step_text.strip() and result.finish_reason == "length":
                    raise gate.GateSendError("risposta interrotta dal limite di output prima di scrivere qualcosa", kind="truncated")
                # What it wrote must fit the page: if not, it is sent back to fix it before the answer ends.
                note = await bench.check() if bench.check is not None and checks < MAX_CHECKS and step_text.strip() and not turn.cancel else None
                if note:
                    checks += 1
                    sid = f"{step}-margins"
                    steps.append({"id": sid, "name": "margin_check", "label": "Controllo dei margini", "status": "error",
                                  "summary": "testo oltre il margine: lo correggo"})
                    await turn.emit("tool", {"id": sid, "name": "margin_check", "label": "Controllo dei margini", "status": "running"})
                    await turn.emit("tool_done", {"id": sid, "ok": False, "summary": "testo oltre il margine: lo correggo"})
                    messages.append(Message(role="assistant", parts=[Part(type="text", text=step_text)]))
                    messages.append(Message(role="user", parts=[Part(type="text", text=note)]))
                    continue
                finished_cleanly = True
                break
            # The model asked for tools: run them, then let it continue.
            a_parts = ([Part(type="text", text=step_text)] if step_text.strip() else []) + [
                Part(type="tool_call", tool_id=c.id, tool_name=c.name, tool_args=c.args, tool_extra=c.extra or None) for c in calls]
            messages.append(Message(role="assistant", parts=a_parts))
            r_parts: list[Part] = []
            images: list[Part] = []
            truncated = result.finish_reason == "length"
            for c in calls:
                sid = f"{step}-{c.id}"[:60]
                label = bench.label_for(c.name, c.args)
                entry = {"id": sid, "name": c.name, "label": label, "status": "running", "summary": ""}
                steps.append(entry)
                await turn.emit("tool", {"id": sid, "name": c.name, "label": label, "status": "running"})
                if truncated:
                    res = ToolResult("Error: your reply was cut off at the output limit, so this call may be incomplete. "
                                           "Retry with smaller edits (edit_file) instead of rewriting whole files.", "risposta interrotta", ok=False)
                elif turn.cancel:
                    res = ToolResult("Cancelled by the user.", "annullato", ok=False)
                else:
                    res = await bench.run_tool(c.name, c.args)
                entry["status"], entry["summary"] = ("ok" if res.ok else "error"), res.summary
                await turn.emit("tool_done", {"id": sid, "ok": res.ok, "summary": res.summary})
                r_parts.append(Part(type="tool_result", tool_id=c.id, tool_name=c.name, text=res.text, is_error=not res.ok))
                for im in res.images:
                    images.append(Part(type="image", blob=im["blob"], mime=im["mime"], width=im["width"], height=im["height"], label=im["label"]))
            messages.append(Message(role="user", parts=r_parts + images))
            await save(reply_id, content=text_total, steps=steps, tokens_in=tokens_in, tokens_out=tokens_out, cost_usd=cost)
        else:
            text_total += ("\n\n" if text_total else "") + f"(Mi sono fermato dopo {max_steps} passaggi: dimmi se devo continuare.)"
            finished_cleanly = True

        fields: dict[str, Any] = {"content": text_total, "steps": steps, "tokens_in": tokens_in, "tokens_out": tokens_out, "cost_usd": cost,
                                  "status": "done" if finished_cleanly and not turn.cancel else "cancelled",
                                  "suggestions": parse_suggestions(text_total), "review": parse_review(text_total) if mode == "review" else None}
        await save(reply_id, **fields)
        if bench.on_changed is not None:
            await bench.on_changed()
        async with SessionLocal() as db:
            final = await db.get(ChatMessage, reply_id)
            await turn.emit("done", {"reply": message_out(final)})
    except Exception as e:  # noqa: BLE001
        if not isinstance(e, gate.GateSendError | gate.GateRefused):
            log.exception("agent turn failed")
        msg = str(e)[:1000] or e.__class__.__name__
        try:
            await save(reply_id, status="error", error=msg, content=text_total, steps=steps, tokens_in=tokens_in, tokens_out=tokens_out, cost_usd=cost)
            async with SessionLocal() as db:
                final = await db.get(ChatMessage, reply_id)
                await turn.emit("error", {"message": msg, "reply": message_out(final)})
        except Exception:  # noqa: BLE001
            log.exception("could not record the failure of an agent turn")
    finally:
        await turn.finish()

