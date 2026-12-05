"""Course states and the tree's status."""

from __future__ import annotations

from app.models import Lesson


async def _course(admin, name: str) -> dict:
    r = await admin.post("/api/courses", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


async def test_course_states(admin, db):
    ok = await _course(admin, "Corso Sano")
    wip = await _course(admin, "Corso Aperto")
    db.add(Lesson(course_id=wip["id"], number=1, title="Lezione 1", status="working"))
    await db.commit()

    d = (await admin.get("/api/dashboard")).json()
    states = {c["id"]: c for c in d["courses"]}
    assert states[ok["id"]]["status"] == "ok" and states[ok["id"]]["reason"] is None
    assert states[wip["id"]]["status"] == "wip"
    assert not {"active_job", "failed_job"} & set(states[ok["id"]])

    tree = {c["id"]: c for c in (await admin.get("/api/tree")).json()}
    assert tree[ok["id"]]["status"] == "ok" and tree[wip["id"]]["status"] == "wip"
    # There are no jobs any more, and so no counts of them.
    assert (await admin.get("/api/dashboard/counts")).status_code == 404


async def test_unfinished_lesson_makes_course_wip(admin, db):
    c = await _course(admin, "Corso In Corso")
    db.add(Lesson(course_id=c["id"], number=1, title="Lezione 1", status="completed"))
    await db.commit()

    async def state():
        d = (await admin.get("/api/dashboard")).json()
        return next(x for x in d["courses"] if x["id"] == c["id"])

    assert (await state())["status"] == "ok"

    db.add(Lesson(course_id=c["id"], number=2, title="Lezione 2", status="working"))
    await db.commit()
    st = await state()
    assert st["status"] == "wip" and st["reason"] == "lessons"
