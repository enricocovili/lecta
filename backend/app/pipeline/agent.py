"""The assistant: a tool-using agent that works on one course.

A turn runs in the background (it survives the browser closing): the model reads and changes the
course through the tools in agent_tools.py, its text and tool activity stream to the UI as events, and
the changes are applied at once. The first write of a turn snapshots the course, so the whole turn can
be undone in one click.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import SessionLocal
from ..egress import gate
from ..egress.schemas import Message, Part
from ..models import Chapter, ChatMessage, ChatSession, Course, ProjectFile
from ..services import blobs, draft, latex, projects, prompts
from ..services import settings as settings_svc
from . import agent_tools as tools
from . import apply as prop
from . import turns
from .turns import Bench, Turn


def running_turn(course_id: int) -> Turn | None:
    """The course assistant's turn running on this course (a lab's or a lesson's assistant runs apart: lab_agent.running_turn,
    lesson_agent.running_turn)."""
    return next((t for t in turns.RUNS.values() if t.course_id == course_id and t.lab_id is None and t.lesson_id is None and not t.finished), None)


# --------------------------------------------------------------------------- snapshots, change summary, undo


async def snapshot_state(db: AsyncSession, course: Course) -> dict[str, Any]:
    rows = (await db.execute(select(ProjectFile.path, ProjectFile.blob, ProjectFile.meta).where(ProjectFile.course_id == course.id))).all()
    chapters = await projects.chapters_of(db, course.id)
    return {
        "files": {p: {"blob": b, "meta": m or {}} for p, b, m in rows},
        "chapters": [{"id": c.id, "slug": c.slug, "title": c.title, "position": c.position, "path": c.path} for c in chapters],
        "preamble": course.preamble_override,
    }


def _lines(blob: str | None) -> list[str]:
    if not blob or not blobs.exists(blob):
        return []
    return blobs.read_text(blob).split("\n")


def summarize(pre: dict[str, Any], cur: dict[str, Any]) -> dict[str, Any]:
    """What changed between two snapshots: files (with line hunks in the new text) and chapters."""
    pre_files = {p: v["blob"] for p, v in pre["files"].items()}
    cur_files = {p: v["blob"] for p, v in cur["files"].items()}
    pre_ch = {c["id"]: c for c in pre["chapters"]}
    cur_ch = {c["id"]: c for c in cur["chapters"]}
    path_to_ch = {c["path"]: c["id"] for c in cur["chapters"]}
    files: list[dict[str, Any]] = []
    handled: set[str] = set()
    # Chapters keep their identity when a renumbering renames their file.
    for cid, c in cur_ch.items():
        old = pre_ch.get(cid)
        if old is None:
            continue
        handled |= {old["path"], c["path"]}
        a, b = pre_files.get(old["path"]), cur_files.get(c["path"])
        if a == b and old["path"] == c["path"]:
            continue
        added, removed, hunks = turns.diff(_lines(a), _lines(b)) if a != b else (0, 0, [])
        if a != b or old["path"] != c["path"]:
            files.append({"path": c["path"], "chapter_id": cid, "op": "modify" if a != b else "rename", "added": added, "removed": removed,
                          "hunks": hunks, **({"old_path": old["path"]} if old["path"] != c["path"] else {})})
    for p in sorted((set(pre_files) | set(cur_files)) - handled):
        a, b = pre_files.get(p), cur_files.get(p)
        if a == b:
            continue
        is_text = p.rsplit(".", 1)[-1].lower() in {e.lstrip(".") for e in projects.TEXT_EXT}
        if a is None:
            op = "create"
        elif b is None:
            op = "delete"
        else:
            op = "modify"
        added, removed, hunks = turns.diff(_lines(a) if is_text else [], _lines(b) if is_text else []) if is_text else (0, 0, [])
        files.append({"path": p, "chapter_id": path_to_ch.get(p) or next((c["id"] for c in pre["chapters"] if c["path"] == p), None),
                      "op": op, "added": added, "removed": removed, "hunks": hunks})
    if pre.get("preamble") != cur.get("preamble") and not any(f["path"] == "preamble.tex" for f in files):
        files.append({"path": "preamble.tex", "chapter_id": None, "op": "modify", "added": 0, "removed": 0, "hunks": []})
    chapters: list[dict[str, Any]] = []
    for cid, c in cur_ch.items():
        if cid not in pre_ch:
            chapters.append({"id": cid, "title": c["title"], "op": "created"})
        elif pre_ch[cid]["title"] != c["title"]:
            chapters.append({"id": cid, "title": c["title"], "op": "renamed", "old_title": pre_ch[cid]["title"]})
    for cid, c in pre_ch.items():
        if cid not in cur_ch:
            chapters.append({"id": cid, "title": c["title"], "op": "deleted"})
    common = [c["id"] for c in sorted(cur["chapters"], key=lambda c: c["position"]) if c["id"] in pre_ch]
    common_pre = [c["id"] for c in sorted(pre["chapters"], key=lambda c: c["position"]) if c["id"] in cur_ch]
    if common != common_pre:
        chapters += [{"id": cid, "title": cur_ch[cid]["title"], "op": "moved"} for cid in common if common.index(cid) != common_pre.index(cid)]
    return {"files": files, "chapters": chapters}


async def margin_check(course_id: int, pre: dict[str, Any] | None, cur: dict[str, Any] | None) -> str | None:
    """The blocks of the draft that this turn wrote and that run past the page's right margin, as a note for the model;
    None when everything it wrote fits (what was already too wide elsewhere is not its doing)."""
    if pre is None or cur is None:
        return None
    found: list[str] = []
    async with SessionLocal() as db:
        course = await db.get(Course, course_id)
        for f in summarize(pre, cur)["files"]:
            if not f.get("chapter_id") or f["op"] not in ("modify", "create") or not f["hunks"]:
                continue
            chapter = await db.get(Chapter, f["chapter_id"])
            if course is None or chapter is None:
                continue
            try:
                res = await draft.render_chapter(db, course, chapter)
            except latex.CompileServiceError:
                continue
            for b in res["blocks"]:
                if b.get("overflow_mm") and any(h["from_line"] <= b["end"] and h["to_line"] >= b["start"] for h in f["hunks"]):
                    found.append(f"- {chapter.path}, lines {b['start']}-{b['end']}: {b['overflow_mm']} mm past the margin")
    if not found:
        return None
    return ("[automatic margin check] These blocks you wrote run past the right margin of the page (in the PDF and in the "
            "draft):\n" + "\n".join(found[:12]) + "\nFix them now with edit_file: \\ul{...}/\\hl{...} instead of \\underline, "
            "\\colorbox or \\mbox; split long formulas (align, multline); p{..} or X columns in tables; long names in \\url or "
            "verbatim. Then answer the user as before.")


async def undo_turn(db: AsyncSession, msg: ChatMessage) -> dict[str, Any]:
    """Restore what the turn changed. Refused (409) when those files changed again since."""
    from fastapi import HTTPException

    change = msg.change or {}
    if not change.get("pre") or change.get("status") != "applied":
        raise HTTPException(status_code=409, detail="niente da annullare")
    session = await db.get(ChatSession, msg.session_id)
    course = (await db.execute(select(Course).where(Course.id == session.course_id).with_for_update())).scalar_one()
    pre, post = change["pre"], change["post"]
    cur = await snapshot_state(db, course)
    pre_blobs = {p: v["blob"] for p, v in pre["files"].items()}
    touched = {p for p in set(pre_blobs) | set(post["files"]) if pre_blobs.get(p) != post["files"].get(p)}
    conflicts = sorted(p for p in touched if cur["files"].get(p, {}).get("blob") != post["files"].get(p))
    if pre.get("preamble") != post.get("preamble") and cur.get("preamble") != post.get("preamble"):
        conflicts.append("preamble.tex")
    if conflicts:
        raise HTTPException(status_code=409, detail={
            "message": "Dopo questa risposta il documento è cambiato: annulla prima le modifiche più recenti", "skipped": conflicts})
    restored: list[str] = []
    for p in sorted(touched - set(pre_blobs)):
        await projects.delete_file(db, course, p)
        restored.append(p)
    for p in sorted(touched & set(pre_blobs)):
        await projects.write_file(db, course, p, blobs.read_bytes(pre_blobs[p]), meta=pre["files"][p].get("meta") or {}, validated=True)
        restored.append(p)
    # Chapters: same rows, same order, same names.
    pre_ids = {c["id"] for c in pre["chapters"]}
    cur_rows = {c.id: c for c in await projects.chapters_of(db, course.id)}
    for cid, row in cur_rows.items():
        if cid not in pre_ids:
            await db.delete(row)
    await db.flush()
    for cid, row in cur_rows.items():
        if cid in pre_ids:
            row.slug = f"_undo{cid}"
    await db.flush()
    for c in pre["chapters"]:
        row = cur_rows.get(c["id"])
        if row is None or c["id"] not in cur_rows:
            row = Chapter(id=c["id"], course_id=course.id, position=c["position"], slug=c["slug"], title=c["title"], path=c["path"])
            db.add(row)
        row.slug, row.title, row.position, row.path = c["slug"], c["title"], c["position"], c["path"]
        row.updated_at = datetime.now(UTC)
    course.preamble_override = pre.get("preamble")
    course.updated_at = datetime.now(UTC)
    msg.change = {**change, "status": "undone", "undone_at": datetime.now(UTC).isoformat()}
    await db.commit()
    prop.recompile_later(course.id, None)
    return {"ok": True, "restored": restored, "skipped": []}


# --------------------------------------------------------------------------- prompts and context


def _scope_note(scope: dict[str, Any], chapter: Chapter | None) -> str:
    bits: list[str] = []
    if chapter is not None:
        bits.append(f"The user is looking at chapter «{chapter.title}» (id {chapter.id}, {chapter.path}).")
    return " ".join(bits)

MODE_NOTES = {
    "ask": "Mode: ask. Decide from the request: explain without touching anything when the user asks a question; change the course with the tools when they ask for a change.",
    "edit": "Mode: edit. The user wants the change made: do it with the tools, then say briefly what you changed.",
    "explain": "Mode: explain. Answer the question or doubt; you have no writing tools and must not propose to have changed anything.",
    "review": "Mode: review. Give feedback on the whole document as described in the review instructions; you have no writing tools.",
}


async def _system(db: AsyncSession, ctx: tools.ToolContext, course: Course, mode: str) -> str:
    text, _ = await prompts.render(db, "agent.system", ctx.nonce)
    parts = [text, MODE_NOTES.get(mode, MODE_NOTES["ask"])]
    if mode == "review":
        parts.append((await prompts.render(db, "agent.review", ctx.nonce))[0])
    overview = await tools.course_overview(ctx, {})
    parts.append(f"Current state of the course (course_overview at the start of this turn):\n{overview.text}\n"
                 f"Language of the notes: {course.language}. Today is {datetime.now(UTC).strftime('%Y-%m-%d')}.")
    if (course.guidelines or "").strip():
        parts.append("The student's guidelines for writing this subject (follow them whenever you write or rewrite text of the course, "
                     f"unless the request says otherwise):\n{course.guidelines.strip()}")
    return "\n\n".join(parts)


def _user_parts(ctx: tools.ToolContext, content: str, scope: dict[str, Any], chapter: Chapter | None, attachments: list[Part]) -> list[Part]:
    parts: list[Part] = []
    note = _scope_note(scope, chapter)
    sel = scope.get("selection") or {}
    if note:
        parts.append(Part(type="text", text=note))
    if sel.get("text"):
        where = f"lines {sel.get('from_line')}–{sel.get('to_line') or sel.get('from_line')} of {chapter.path}" if chapter and sel.get("from_line") else "the open chapter"
        parts.append(Part(type="text", text=f"The user selected this text in the draft ({where}; maths shown as $tex$). "
                                            "Locate it in the source with grep/read_file before editing it:\n" + tools.fence(ctx, str(sel["text"])[:20000], "selected text")))
    parts += attachments
    parts.append(Part(type="text", text=content))
    return parts


async def _attachments(db: AsyncSession, ctx: tools.ToolContext, scope: dict[str, Any]) -> list[Part]:
    out: list[Part] = []
    for att in (scope.get("attachments") or [])[:10]:
        try:
            sid = int(att["source_file_id"])
        except (KeyError, TypeError, ValueError):
            continue
        args: dict[str, Any] = {"source_file_id": sid}
        if att.get("page"):
            args["page"] = int(att["page"])
        res = await tools.run_tool(ctx, "view_source_page" if att.get("page") else "read_source", args)
        out.append(Part(type="text", text=f"Attachment: {res.text}"))
        for im in res.images:
            out.append(Part(type="image", blob=im["blob"], mime=im["mime"], width=im["width"], height=im["height"], label=im["label"]))
    return out


# --------------------------------------------------------------------------- the loop


async def start_turn(session: ChatSession, user_msg: ChatMessage, reply: ChatMessage) -> Turn:
    turns.purge()
    turn = Turn(reply_id=reply.id, session_id=session.id, course_id=session.course_id)
    turns.RUNS[reply.id] = turn
    turn.task = asyncio.get_running_loop().create_task(_run(turn, user_msg.id))
    return turn


async def _prepare(turn: Turn, user_msg_id: int) -> Bench:
    reply_id = turn.reply_id
    state: dict[str, Any] = {"pre": None}
    async with SessionLocal() as db:
        user_msg = await db.get(ChatMessage, user_msg_id)
        session = await db.get(ChatSession, user_msg.session_id)
        course = await db.get(Course, session.course_id)
        scope = user_msg.scope or {}
        mode = scope.get("mode") if scope.get("mode") in MODE_NOTES else "ask"
        chapter = await db.get(Chapter, int(scope["chapter_id"])) if scope.get("chapter_id") else None
        if chapter is not None and chapter.course_id != course.id:
            chapter = None
        ai = await settings_svc.get_section(db, "ai")
        nonce = gate.new_nonce()
        ctx = tools.ToolContext(course_id=course.id, nonce=nonce, mode=mode)
        system = await _system(db, ctx, course, mode)
        messages = await turns.history(db, session.id, user_msg.id)
        first_chapter = (await projects.chapters_of(db, course.id))[:1]
        meta = {"agent": True, "mode": mode, "user_message": user_msg.content, "selection": scope.get("selection"),
                "chapter_path": chapter.path if chapter else None, "first_chapter_path": first_chapter[0].path if first_chapter else None}
        attachments = await _attachments(db, ctx, scope)
        messages.append(Message(role="user", parts=_user_parts(ctx, user_msg.content, scope, chapter, attachments)))
        course_id, session_id = course.id, session.id

    async def before_write(db: AsyncSession, course: Course) -> None:
        if state["pre"] is None:
            state["pre"] = await snapshot_state(db, course)

    async def after_write() -> None:
        async with SessionLocal() as db:
            course = await db.get(Course, course_id)
            cur = await snapshot_state(db, course)
        summary = summarize(state["pre"], cur)
        state["cur"] = cur
        await turns.save(reply_id, change={"status": "applied", **summary, "pre": state["pre"], "post": {
            "files": {p: v["blob"] for p, v in cur["files"].items()}, "chapters": cur["chapters"], "preamble": cur["preamble"]}})
        await turn.emit("change", {"files": summary["files"]})

    async def on_changed() -> None:
        if state["pre"] is not None and state.get("cur") is not None:
            focus = next((f["path"] for f in summarize(state["pre"], state["cur"])["files"] if f["path"].startswith("chapters/")), None)
            prop.recompile_later(course_id, focus)

    async def check() -> str | None:
        return await margin_check(course_id, state["pre"], state.get("cur"))

    ctx.before_write, ctx.after_write = before_write, after_write
    return Bench(
        system=system, messages=messages, meta=meta, mode=mode, specs=tools.specs_for(mode),
        run_tool=lambda name, args: tools.run_tool(ctx, name, args), label_for=tools.label_for,
        gctx=gate.GateContext(chat_session_id=session_id, course_id=course_id, title="Assistente"),
        max_steps=ai.agent_max_steps, max_tokens=ai.max_output_tokens, on_changed=on_changed, check=check,
    )


async def _run(turn: Turn, user_msg_id: int) -> None:
    await turns.drive(turn, lambda: _prepare(turn, user_msg_id))

