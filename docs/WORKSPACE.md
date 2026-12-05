# Courses

How a course is organised and found. Lessons and labs, where the work happens, are in [LESSONS.md](LESSONS.md) and
[LABS.md](LABS.md); their assistant's API is in [AI-WORKSPACE.md](AI-WORKSPACE.md).

## A course

A course is a name (with an address, a year, a language and tags) and its lessons. There is no study text any more:
no chapters, no LaTeX, no draft and no course assistant (DECISIONS 146), and nothing is published (DECISIONS 145).

**A course** opens on its page (`/admin/courses/{id}`):

* **Lezioni**: its lessons, with the «Completata» switch and «Nuova lezione».
* **Laboratori**: the labs of its lessons (files and comments), each a click from its lab and its lesson.
* **Impostazioni della materia** (the gear, for its owner and the admins): name, address, year, language, tags, and
  deleting the course with its lessons and labs (type its address to confirm).

A reader («Lettore») sees the same page read-only; an author («Autore») sees only their own courses (DECISIONS 125, 145).
The home page lists the courses with the lesson last written in («Continua: …»).

## Search

`/admin/search` (and the box at the top) looks through the courses one may read: course names and lesson titles, and
the notes typed on the lessons' pages, with the match highlighted in a snippet. `GET /api/search?q=` →
`{"titles": [{type: "course" | "lesson", …}], "notes": [{course_id, course_name, lesson_id, number, title, page,
snippet}]}`; in `snippet` the match is between `<<` and `>>`.

Backups of the whole installation: [DEPLOY.md](DEPLOY.md#backup-and-restore).
