"""Course states, nav counts, tree status."""

from __future__ import annotations

from app.models import Job, Lesson


async def _course(admin, name: str) -> dict:
    r = await admin.post("/api/courses", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


async def test_course_states(admin, db):
    ok = await _course(admin, "Corso Sano")
    busy = await _course(admin, "Corso Occupato")
    db.add(Job(kind="example", title="Lezione 6", status="running", progress=0.5, course_id=busy["id"]))
    db.add(Job(kind="demo.sleep", title="hidden", status="running", course_id=ok["id"]))
    await db.commit()

    d = (await admin.get("/api/dashboard")).json()
    states = {c["id"]: c for c in d["courses"]}
    assert states[ok["id"]]["status"] == "ok"
    assert states[busy["id"]]["status"] == "working"
    assert states[busy["id"]]["active_job"]["title"] == "Lezione 6"

    tree = {c["id"]: c for c in (await admin.get("/api/tree")).json()}
    assert tree[ok["id"]]["status"] == "ok" and tree[busy["id"]]["status"] == "working"

    counts = (await admin.get("/api/dashboard/counts")).json()
    assert set(counts) == {"jobs_active"}
    assert counts["jobs_active"] >= 2


async def test_failed_job_marks_error(admin, db):
    c = await _course(admin, "Corso Fallito")
    db.add(Job(kind="example", title="Import", status="failed", error="boom\ndetails", course_id=c["id"]))
    await db.commit()
    d = (await admin.get("/api/dashboard")).json()
    st = next(x for x in d["courses"] if x["id"] == c["id"])
    assert st["status"] == "error" and st["reason"] == "job" and st["failed_job"]["error"] == "boom"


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
