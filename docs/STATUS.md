# Status

All seven milestones are implemented, each committed after its build, tests and README update:

| # | Milestone | Commit |
|---|-----------|--------|
| 1 | Skeleton: compose + networks, Node server + `/api` proxy, FastAPI, Postgres/pgvector, job queue, setup wizard, auth, courses/chapters, folder view, homepages, public/private boundary | `Milestone 1` |
| 2 | LaTeX: compile service (incremental, figure cache, sandbox), editor + PDF preview + error navigation, revisions, publishing | `Milestone 2` |
| 3 | Providers, privacy gate (approvals, plans, audit, costs), fake provider | `Milestone 3` |
| 4 | Ingestion stages 1–4, diagrams → LaTeX, review queue with per-hunk diffs | `Milestone 4` |
| 5 | Hybrid retrieval with local embeddings (benchmark + lexical fallback), Uncategorized inbox, phone quick upload | `Milestone 5` |
| 6 | Review chat with streamed replies and diff proposals | `Milestone 6` |
| 7 | Search, export/backup, rate limiting, recovery CLI, mobile/privacy checks, docs | `Milestone 7` |

The stack is deployed on this server as the compose project `lecta` and has
**not been set up yet**: the admin account is yours to create. Get the setup code
with `docker compose logs backend | grep "setup code"` (or
`docker compose exec backend cat /data/secrets/setup-code`), open the site and
follow the wizard. No reverse-proxy configuration was created; point yours at
`http://lecta-frontend:4321` on `webnet`.

## Interface redesign (after milestone 7)

The whole frontend was redesigned after `docs/Lecta — nuova interfaccia.pdf`
(DECISIONS 51–56): new top bar / sidebar / phone tab bar, Home with activity list and
course cards, Mappa collegamenti (`/admin/map`, `GET /api/concepts`; removed since, DECISIONS 133), the editor with
side-by-side AI review, the public landing page and PDF reader (document / presentation),
and every other page restyled and translated to Italian. New backend endpoints (additive):
`GET /api/concepts`, `GET /api/dashboard/counts`, `GET /api/public/courses.zip`; `/api/dashboard`
gains `activity` and `courses`, `/api/tree` gains per-course `status`, `sources`,
`pending_reviews`, public courses gain page ranges, and the site settings gain `byline`.
Verified with the backend suite (102 tests) and the browser suite (11 tests, labels now Italian).

## Autonomous platform (after the redesign)

Imports run by themselves and the platform has fewer moving parts (DECISIONS 57–65):

* **Import**: local extraction of text (with sub/superscripts), embedded images and
  vector drawings; pages go to a vision model only when text isn't enough; one
  parallel reading step writes the LaTeX (math included, pictures as plain
  figures); one compile check with at most one AI fix; written straight
  into the course (new chapter / appended) or to *Da smistare* when unsure. On the
  55-slide deck already on this server, extraction takes ~2.4 s: 12 overlay steps
  skipped, 28 pages read from text, 15 (display math) with their picture, 12 pictures.
* **Removed**: approvals and session grants, the privacy gate (ZDR/local flags,
  provenance, transport tickets, payload copies), the review queue, the revision
  history, figure regeneration, diagram → TikZ recreation, per-chapter publication
  flags and publication snapshots.
* **Chat**: edits appear as an inline diff in the editor; *Accetta* writes them.
* **Publishing**: ON/OFF; published courses are rebuilt ~2 min after the last change.
* **Study text** (DECISIONS 66–69): after the reading step, a writing step turns the
  class notes (`.md`/`.txt`) and the material into prose to study from, following
  the notes; without notes the material is summarised. The upload warns when there
  is no notes file (quick phone uploads excepted). Stepper: Estrazione › Lettura ›
  Stesura › Inserimento.
* **Settings → AI e costi**: disclaimer, request limits, costs and the call log.
* Migration `0008` (applied on this server; nothing pending was lost: there were no
  proposals, inbox items, chapters or publications).

Verified with the backend suite (**97 tests**: `scripts/test.sh`), the browser suite
(**11 tests**: `scripts/e2e.sh`) and `scripts/smoke.sh`. Not measured yet: the speed
and output quality of a real import with the configured provider (the fake provider
only checks the mechanics).

## AI workspace (after the autonomous platform)

The interface no longer edits LaTeX; it is built around the draft and the assistant (DECISIONS 70–77,
contract in `docs/AI-WORKSPACE.md`):

* **Draft**: every chapter typeset by LaTeX block by block (SVG, cached per block and counter state, DECISIONS 94),
  blocks mapped to source lines; full PDF on demand.
* **Assistant**: agent with tools over the whole course (files, `main.tex`, preamble, chapters, sources
  with page images), changes applied at once, **undo per turn**, background turns with replayable
  events, select-to-ask toolbar, document review with score and issues.
* **Downloads**: LaTeX source `.zip` (working and public), PDF.
* **Backend**: tool calling in the gateway and the three real adapters (request/reply mapping tested
  with stubbed transports; **not exercised against the real services**), migration `0009`.
* **Not measured**: quality, cost and latency of the assistant with real models; the fake provider only
  checks the mechanics.

## Lessons (after the AI workspace)

Taking notes during the lecture, and using them as the input of the text (DECISIONS 78–84, contract in
`docs/LESSONS.md`):

* **Lessons**: slides (PDF) with, per page, Markdown notes next to the slide and pen strokes over it (pen, highlighter,
  stroke eraser, undo/redo; mouse, stylus and finger with palm rejection), blank pages to write more, autosave that
  survives a lost connection, screen kept on, layouts for tablet and foldable laptop. New `/admin/lessons` (removed since, DECISIONS 135).
* **Downloads**: PDF with the strokes drawn on it, the notes as Markdown.
* **Lesson → text**: the import takes the annotated slides (as pictures), the notes (a section per slide) and the handwritten
  pages; one lesson is one chapter; notes and slides stay paired all the way.
* **Lesson ↔ chapter**: a lesson remembers its chapter (`lessons.chapter_id`, migration `0013`) and its text sits between
  «lezione N» markers; changing the lesson and generating again updates that section in place, integrated with what is there
  (the previous version goes to the writing step), instead of a new chapter. See `docs/LESSONS.md`.
* The top bar of the course workspace no longer has the *Revisione AI* button.
* **Guidelines** per subject, asked at every generation (lesson, or upload into a chosen subject) with a notice when there are
  none; used by the writing step and by the assistant. Migration `0010`.
* Verified with the backend suite (**152 tests**: `DEV=1 scripts/test.sh`) and the browser suite (**23 tests**:
  `scripts/e2e.sh`, including drawing with the mouse, synthetic pen and touch events, the eraser, undo, autosave across a
  reload, the guidelines dialog and the phone layout).
* **Not measured**: quality of the text with the strokes as pictures on real models (the fake provider only checks the
  mechanics); the drawing feel on a real tablet/stylus (tested in the browser with mouse and synthetic pen/touch events).

## Renamed to Lecta

The app was called Appunti until 2026-10-02 (DECISIONS 91–92). What changed and where it stands:

* **Done and verified**: the name in the UI and prompts, the LaTeX macros and markers (`\lecta…`), cookies, storage keys,
  env vars (`LECTA_*`), the compose project / services / images / database / socket. Backend suite, the 29 browser tests
  and `scripts/smoke.sh --full` pass under the new names.
* **This server** moved with a one-off migration script (rehearsed first on a copy of the real data: both courses compile
  in draft and publish mode, the undo snapshots still match the files, nothing needed re-indexing). It now runs as the
  compose project `lecta`; the Caddy site `appunti.enricocovili.com` points at `lecta-frontend:4321`. The public host name
  is unchanged on purpose (passkeys are bound to it).
* **Cleaned up** (2026-10-02): the stopped `appunti-*` containers, images, networks and `appunti_*` volumes, the
  `appunti-before-lecta-*` backups and the older `appunti-preview*` stack are gone, so there is no way back to the old
  installation. The script is removed too (it is in the git history before the commit that deletes it). Only the public host name
  `appunti.enricocovili.com` keeps the old name.
* **Not renamed**: `docs/Lecta — nuova interfaccia.pdf` still shows the old name inside the prototype.

## A simpler interface (#17)

* **Navigation** (DECISIONS 95): the sidebar keeps the places of work and the subjects; Home from the title, search from the
  top bar, Attività and Impostazioni from the user menu. Buttons say what they do («Aggiungi al testo»), without
  «con l'AI».
* **No upload page** (DECISIONS 96): the study text of a subject is made from its lessons; `/admin/upload`, `/admin/quick`
  and the upload API are gone.
* **No «Da smistare»** (DECISIONS 97): placement picks a chapter of the lesson's course or starts a new one; the inbox and
  its table are gone (migration `0019`; the inbox on this server was empty).
* **Course page** (DECISIONS 98): a course opens on its lessons and chapters; the text is at `/admin/courses/{id}/testo`.
  The **Laboratori** section lists the labs of the course's lessons (#24, `docs/LABS.md`).

## Più utenti (#69)

Done in 17 steps (#70–#86, DECISIONS 114–130); the plan that guided them is in the git history (`docs/MULTI-USER.md`,
deleted with the last step).

* **Accounts**: `users` with a role (Lettore, Autore, Amministratore) and a disabled flag; no sign-ups: an admin makes
  invite links (username and password, an optional passkey, seven days, once) and recovery links (a new password) in Settings → Utenti.
* **Content per owner**: every course has an owner; editors see their own courses, viewers
  and admins everything; others' lessons and labs are never an editor's. Jobs, conversations, search, the assistant's
  retrieval and the costs follow the user. Whoever may not change something reads it, with no tools.
* **Tests**: `tests/test_access.py` (every route's level), `tests/test_ownership.py` (cross-user sweep), browser spec
  `e2e/tests/08-passkeys.spec.ts`. Ideas left out of the plan are on the board (💡 Idea, P2).

## A simpler app

* **No map** (DECISIONS 133): `/admin/map` and `GET /api/concepts` are gone; the embeddings stay for search and retrieval.
* **Home = the subjects** (DECISIONS 134): `/admin` lists the subjects with their state; `/admin/courses`
  redirects there. The job list is in Attività, the assistant's turns in its panel, the AI review on the course page.
* **No list of all the lessons** (DECISIONS 135): a course's lessons are on its page, «Nuova lezione» is a dialog
  opened from the home page, the course page and the text; the phone's bottom bar is gone.
* **«Continua»** (DECISIONS 136): each subject's card, and its row in the list view, links to the lesson last written in.
* **No readers' notes** (DECISIONS 142): comments and suggestions on the blocks of a published course are gone, with
  `api/notes.py` and the `draft_notes` table (migration 0035).
* **No «Integra appunti»** (DECISIONS 143): a lesson's notes and slides are no longer written into the study text. The
  import pipeline (extraction, reading, writing, placement, `api/uploads.py`), the source files and their viewer, the
  vision/handwriting/writing/classification roles and their prompts are gone; the uploads, sources and manifests are
  dropped by migration 0036.
* **No retrieval index** (DECISIONS 144): the chapters are no longer chunked and embedded; `find_related`, the
  Embeddings settings, `/api/index/*` and the local embedding model (fastembed, ONNX) are gone, and so is pandoc from
  the image. Migration 0037 drops `index_chunks` and `index_state`.
* **No public site** (DECISIONS 145): courses are never published. The publishing switch, the automatic rebuilds, the
  public home page, reader and search, the public PDFs and LaTeX zips are gone; `/` leads to the sign-in, editors read
  only their own courses, and the site settings keep only the app's name. Migration 0038 drops `publications` and the
  courses' publishing columns. The links that share one lesson (`/s/<token>`) stay.
* **No study text** (DECISIONS 146): a course is its lessons and labs. The chapters, the draft and its page
  (`…/testo`), the course assistant and its review, LaTeX (projects, templates, compile, PDF and source downloads,
  «Esporta tutto») and the `latex` service are gone. Search covers course names, lesson titles and the lessons'
  notes. Migration 0039 drops `chapters`, `project_files`, `builds` and the course conversations.
* **No job queue** (DECISIONS 147): nothing ran in the background any more, so the `worker` service, the jobs API,
  the Attività page and the course states «In lavorazione» / «Errore» are gone; the backend does the start-up
  housekeeping. Migration 0040 drops `jobs`, `job_logs` and `job_steps`.

## Definition of done: how each point is verified

| Requirement | Evidence |
|-------------|----------|
| `docker compose up -d` (with `webnet` existing) starts everything | done on this server; all 3 services healthy |
| `lecta-frontend` reachable on `webnet` | `scripts/smoke.sh` (curl from a container on `webnet`) |
| no published ports, nothing else on `webnet` | `scripts/smoke.sh` (`docker inspect` of every container) |
| everything configured from the browser after the wizard | Settings covers account/2FA, providers, models, prompts, privacy, AI and costs, backup; `e2e/tests/02-providers.spec.ts` configures a provider and every role from the UI |
| anonymous users reach only the sign-in and the lessons shared by link | `tests/test_boundary.py`: every route × every method (with and without bodies, forged cookies) → 404; no course is public (`test_no_course_is_public`); admin pages 404 in the browser (`e2e 01`) |
| docs: running, service name + port, backup/restore, adding a provider, architecture | `docs/DEPLOY.md`, `docs/DEVELOPMENT.md`, `docs/ARCHITECTURE.md` |

Test totals at the final commit: **83 backend tests** (`scripts/test.sh`),
**11 browser tests** (`scripts/e2e.sh`, Playwright/Chromium), and
`scripts/smoke.sh --full` (deployment invariants plus SSE, WebSocket and a
512 MB streaming upload through the proxy). The backup/restore scripts were
tested with a full round trip on an isolated copy of the stack.

## Open work

Open work, ideas and bugs are tracked on the [Features board](https://github.com/users/enricocovili/projects/1); see
"Planning" in `docs/DEVELOPMENT.md`. Known gaps in what was built:

* **Real AI providers and models**: the Anthropic, OpenAI and Gemini adapters were never called against the real
  services; quality, cost and latency of the assistant and of lessons with strokes as pictures are
  unmeasured. The fake provider only checks the mechanics.
* Drawing was tested with mouse and synthetic pen/touch events, not on a real tablet and stylus.
* Language detection is a heuristic.
* `docs/PLAN.md` describes the architecture before the redesigns; the interface prototype PDF still shows the old name.

## Limitations (by design)

* **Rate limits are in memory** (per backend process; there is only one).

## Known issues

* The frontend build prints a harmless Astro warning about Shiki and CSP (Shiki isn't used).
* PyMuPDF logs a deprecation warning for the `fitz` import name.

## Where things are

* Running: `docs/DEPLOY.md` · tests: `docs/DEVELOPMENT.md` · architecture: `docs/ARCHITECTURE.md`
* Design: `docs/PLAN.md` · decisions and alternatives: `docs/DECISIONS.md`
* AI gateway: `backend/app/egress/` · pipelines: `backend/app/pipeline/`
* Frontend proxy: `frontend/server.mjs`
