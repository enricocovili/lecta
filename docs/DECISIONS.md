# Decisions log

Format: **decision** — reason. *Alternative:* main alternative considered.

## Repository / process

1. **`appunti/` is its own git repository**, not part of the parent `projects/` repo.
   The parent repo holds an unrelated collage editor with uncommitted deletions;
   committing there would mix histories. *Alternative:* commit into the parent repo.

## Deployment

2. **Three networks**: `internal` (`internal: true`, no internet), `egress` (backend and
   worker only, to reach AI providers), external `webnet` (frontend only).
   The DB and compile service can't reach the internet. *Alternative:* one default network.
3. **The compile container runs with `network_mode: none`** and serves HTTP over a unix
   socket on a shared volume. This meets "no network in the compile container"
   literally and still gives request/response semantics. *Alternative:* an internal
   network, or a file-drop queue.
4. **Two data volumes**: `app-data` (secrets, uploads, blobs; not mounted in the compile
   container) and `latex-work` (build dirs). This limits what a TeX sandbox escape could
   read. *Alternative:* a single volume.
5. **Frontend port 4321** (Astro's default). README: `lecta-frontend:4321`.
6. **Setup wizard requires a one-time setup code**, printed to the backend log and
   stored in `app-data/secrets/setup-code`, so whoever reaches the public URL first
   can't claim the instance. Still done entirely in the browser.
   *Alternative:* first visitor wins.
7. **Secure cookies are "auto"**: `Secure` is set when the request came over HTTPS
   (`X-Forwarded-Proto: https`), so local HTTP testing still works. Can be forced with the
   optional env `LECTA_COOKIE_SECURE=always`. *Alternative:* always Secure (breaks local HTTP tests).

## Access

8. **Anonymous access to any private API route or admin page returns 404**, not 401 or a
   redirect. `/login` and `/setup` are public; the (generic) 404 page has a small
   "sign in" link. *Alternative:* redirect to login (reveals which routes exist).
9. **405/422 can't leak private routes**: the guard runs before routing, so
   anonymous requests to private paths get 404 whatever the method or body.
   *Alternative:* per-route dependencies only (FastAPI parses bodies before
   dependencies, so malformed JSON would return 422 and reveal the route).
10. **UI language is English**, including the public site; generated notes use the
    course language. *Alternative:* Italian UI.
11. **Custom Postgres job queue** instead of procrastinate: a small table with
    `SKIP LOCKED` claims, LISTEN/NOTIFY, heartbeats and memoised steps
    (`job_steps`). Resumable jobs are central to the privacy gate: a job parks
    while waiting for approval and resumes without re-sending anything.
    *Alternative:* procrastinate (less control over progress, logs and resume).
12. **Manual edits coalesce into one revision per 10-minute window**; accepted AI
    proposals, restores, structure changes and publishes always create their own
    revision. *Alternative:* a revision per autosave.
13. **`main.tex` has a managed `\include` block** between marker comments, rewritten
    when chapters are added, renamed or reordered; the rest of `main.tex` is freely
    editable. *Alternative:* generate `main.tex` entirely (no manual edits).
14. **`preamble.tex` is generated at build time** from the course override or the
    global template, and is not an editable project file. *Alternative:* a
    per-course copy that would silently diverge from the template.

## LaTeX

15. **Persistent build dir + per-job temp dir**: each project keeps a persistent
    `latex-work/<course>/draft` dir (so latexmk is incremental); every run gets a
    fresh temporary HOME/TMPDIR/TEXMFVAR. Publishing uses a fresh dir (clean build).
    *Alternative:* copy everything into a temp dir per job (no incremental builds).
16. **Draft/publish flags through a generated root file**: `_root.tex` says `\includeonly{…}` (the chapter being
    edited) and, when publishing, `\PassOptionsToPackage{disable}{todonotes}`, then `\input{main}` (with
    `-jobname=main`). No `-usepretex` or shell tricks. *Alternative:* rewrite main.tex per build.
17. **Figures are body-only files** (precompiling replaced by `\input`, 139) (`figures/x.tex` holds just the tikzpicture etc.),
    wrapped at build time in `standalone[varwidth]` with the course preamble, and
    included via `\lectafigure`. Cache key: figure source + preamble + engine +
    referenced images. *Alternative:* full standalone documents per figure.
18. **Per-chapter public PDFs are cut from the full build** using the PDF outline
    (chapter bookmarks from hyperref), rather than compiling each chapter separately.
    This is cheap on the weak CPU, and page numbers and cross-references stay
    consistent. *Alternative:* one `\includeonly` build per chapter.
19. **LuaTeX's Lua `io` library isn't restricted by `openin_any`**; rather than
    `--safer` (which breaks fontspec/luaotfload), the compile container simply has
    nothing sensitive mounted. Documented as a known limitation.
20. **The editor's preamble entry edits a per-course override.** The global
    template is edited in Settings → LaTeX.

## Providers & privacy gate

21. **Raw REST adapters instead of provider SDKs** (httpx through one transport module):
    fewer dependencies, and the isolation test can ban SDK imports outright.
    *Alternative:* official SDKs, wrapped.
22. **Transport tickets**: the transport refuses any call without a single-use,
    short-lived ticket bound to the provider's scheme+host, which only `gate.py`
    issues. This enforces "no request without the gate" at runtime, not just statically.
    *Alternative:* a static check alone.
23. **Provenance is attached by server code, never by models**: each content part
    lists refs (`source:<file>:p<n>`, `generated:<request_key>`, `chapter:…`, `user:…`,
    `prompt:…`). Job follow-ups are auto-approved only if every ref is covered by
    the approved plan, earlier approvals of the same job, or outputs of the same job.
    Parts without provenance are never auto-approved. *Alternative:* content
    hashing (fragile for crops/renders).
24. **Local providers skip approvals but are still audited**; the "local" flag is,
    like ZDR, my own attestation.
25. **Testing a connection / fetching models is also gated by ZDR** (it's a call to
    the provider). It sends only the API key and is audited as `authorization=test`.
    *Alternative:* allow tests for any provider.
26. **Fallback models**: used when the primary call fails. For jobs, only if the
    fallback provider was part of the approved plan; for single approvals, not at all
    (the approval names one provider). *Alternative:* re-ask for approval on fallback.
27. **The fake provider uses local-only request `meta`** (structured hints that real
    adapters never send) to produce deterministic, compilable outputs for every task.
28. **Deselected plan items are excluded from cloud requests.** Local-only processing
    (e.g. Markdown → LaTeX with pandoc) still uses them. *Alternative:* drop them entirely.

## Ingestion & review

29. **Typed PDF pages skip the vision model**: their text layer goes to the writer
    as text (cheaper, and less data leaves the server). Slides, annotated slides,
    scans and photos get a vision/handwriting call. Embedded images are still
    recreated as diagrams. *Alternative:* a vision call for every page.
30. **Images referenced from Markdown are figures, not pages**: they aren't
    transcribed as handwriting; they go to the diagram pipeline.
31. **Figures get temporary keys during generation** (`f<job>x<n>`) and are renamed
    to unique `figures/<chapter>-figN.tex` names when the proposal is built.
32. **Model LaTeX is sanitised before use**: `\documentclass`, `\usepackage`,
    `\input`/`\include`, `\write18`, `\openout`… lines are commented out and
    `\chapter` becomes `\section` (the chapter title is set by the app). The compile
    sandbox is a second barrier. *Alternative:* rely on the sandbox alone.
33. **Proposals start as `testing`** and become `pending` (shown for review) only after
    validation and a test build. The build uses `\includeonly` for the affected chapter.
34. **Merge edits must match exactly once**; if the model's search/replace edits don't
    apply, the new material is appended at the end with a `\review` note rather
    than dropped. *Alternative:* fail the proposal.
35. **Accepting after the base changed**: the stored search/replace edits are
    re-applied to the current file; if that fails the accept is refused (409).
36. **Uploading into a course without chapters** always creates a new chapter
    (the classifier isn't called).
37. **Unknown language → majority language of the sources**; mixed sources use the
    course language (if a course was chosen) and add a `\review` note.

## Categorisation

38. **Chunk size by words, not tokens**: ~60 words (≈100 word-piece tokens for this
    multilingual model, whose max input is 128) with a 12-word overlap. This avoids
    depending on the tokenizer internals. *Alternative:* exact tokenizer counts.
39. **Only the worker loads the embedding model** (it stays resident there); the
    backend never loads it. Placement runs in the worker, so the backend doesn't
    need it. *Alternative:* load it in both (double the RAM).
40. **Incremental indexing by polling** (every 30 s, chapters whose file blob or
    embedding model changed since `index_state`) instead of hooks on every
    autosave. It's simple, robust and cheap because unchanged chunks keep their
    embeddings (content hash). *Alternative:* enqueue a job on each save.
41. **Hybrid score** = 0.4 · lexical keyword coverage + 0.6 · normalised cosine
    ((cos − 0.2)/0.6, clipped), per chapter (best chunk). Lexical-only mode uses
    keyword coverage alone. Courses without chapters are also candidates.
42. **Inbox assignment is its own job with its own plan**: the generated notes are
    one plan item (`bundle:<id>`); merging still asks separately for the target
    chapter's source.

## Review chat

43. **Streaming uses POST + fetch** (SSE format parsed client-side) rather than
    EventSource, so the call that triggers a provider request carries the CSRF token.
    *Alternative:* EventSource over GET.
44. **The exact request is built when the message is posted** and stored with it. The
    approval shows that exact payload, and the send step uses it (with my edits).
    Nothing is rebuilt after approval.
45. **Chat edits use the same fenced ```edits JSON contract** (search/replace or full
    content). `main.tex` and new chapter files can't be created from the chat.
    Invalid edits are reported in the chat and not applied.
46. **Session grants cover "any message I type" (`user:*`) and the listed documents in
    any version (`chapter:<course>:<path>@*`)**, for one provider, until logout
    (grants are bound to the login session) or expiry. Anything else asks again.

## Polish

47. **Anonymous traffic is rate limited per IP** in the ASGI guard (300 req/min for
    public endpoints, 60/min for probes of private URLs, which then get 429 on every
    path, so existence still doesn't leak). Authenticated admin requests aren't limited.
48. **Export is streamed** (zipfile writing into a non-seekable sink, file by file), so
    large libraries don't need temporary space or memory. Uploaded originals are optional.
49. **Backup = pg_dump + tar of `app-data` and `secrets`**; build dirs are disposable.
    `restore.sh` resets the DB role password to the restored secret, so the restored
    database and `secrets` volume stay consistent. *Alternative:* raw volume copies
    (needs the DB stopped, less portable).
50. **A small recovery CLI** (`python -m app.cli reset-password | disable-2fa | logout-all | setup-code`)
    for a single-admin instance that has no other way to recover a lost password or 2FA device.

## Interface redesign

51. **The UI follows the prototype in `docs/Lecta — nuova interfaccia.pdf`** and is
    in Italian throughout (the backend's user-facing titles, warnings and errors too;
    prompts sent to models stay in English). Warm paper palette with a dark variant,
    Newsreader for titles, Inter for the UI, JetBrains Mono for code. The fonts are
    bundled from `@fontsource-variable/*`, so the CSP stays `font-src 'self'`.
52. **Theme: system by default, forced light/dark via the moon/sun button**, remembered
    per browser (`public/theme.js`, a blocking script in `<head>` so the page never flashes).
53. **Course status (Completata / In corso / In lavorazione / Errore) is derived, not stored**
    (`services/overview.py`): the latest draft/publish build, the latest finished job, active jobs and the lessons.
    A failed compile shows up on the course's card even without a job (134). A course with a lesson not yet
    «Completata» is «In corso» (`wip`, yellow, reason `lessons`): it is a work in progress, not a finished subject.
    An error or a running job takes precedence, and `wip` is not polled (nothing is running).
54. *(Removed by 133.)* **Mappa collegamenti is computed on request** (`services/concepts.py`) from section
    titles (normalised lexical match, always) plus stored embeddings when they are enabled
    (averaged per section, compared in SQL; the backend never loads the model), cached until
    a .tex file, chapter or index chunk changes.
55. **The AI review uses its own line diff** (`review/diff.ts`, Myers) with per-hunk
    Accetta / Scarta, side by side or inline with the preview PDF, inside the editor
    workspace. Undecided hunks are applied as proposed, as before.
56. **The public reader renders the published PDF with pdf.js** (document or presentation
    mode, index from the PDF outline). `/api/public/courses.zip` streams every published
    PDF ("Scarica tutto").

## Autonomous platform (after the redesign)

The platform was simplified to run by itself: no approvals, no review queue, no
revision history, no privacy gate, publishing ON/OFF. This supersedes #11 (parking
for approvals), #12 (revisions), #21–28 (privacy gate, tickets, provenance, ZDR,
local flag, plan deselection), #29–35 (vision per slide, diagrams → LaTeX,
proposals), #42 (inbox plans), #44–46 (chat approvals, grants, proposals) and #55
(per-hunk review), and #18 now serves only the public reader.

57. **Text + images instead of a vision call per slide.** PDFs are read locally
    (`pipeline/pdfextract.py`): text layer in reading order with sub/superscripts
    rebuilt from span positions, embedded images and vector drawings (clustered
    drawing commands) as pictures, theme graphics/logos/repeated footers dropped,
    beamer overlay steps skipped. A page is sent with its picture only when the
    text can't carry it (scans, garbled layers, ink, display math from CMEX fonts,
    formulas as images), and never alone: at most 4 page pictures per request.
    *Alternative:* a VLM call per page (what made imports slow).
58. **One reading step writes the LaTeX** (math included) for ~10 pages per request,
    all units in parallel; no second "study notes" rewrite, no diagram recreation.
    The output is a faithful conversion (no summarising, no translation); the
    prompt is editable. *Alternative:* keep `notes.write` (slower, rewrites twice).
59. **Plain-text replies with `%%` header lines** (`%%TITLE`, `%%FIGURE`, `%%DROP`,
    `%%END`) instead of JSON: JSON escapes silently corrupt `\frac`, `\beta`… A reply
    cut off at the output limit splits the unit in two and retries.
60. **Pictures are copied as image files** and placed with `\lectaimage`
    (plain `\includegraphics`, no standalone compile). A fallback definition is
    appended to every preamble at build time so courses with an overridden
    preamble still compile.
61. **Written straight into the course, exactly once.** A new chapter, or appended
    at the end of the target chapter (no AI merge). The course row is locked and the
    job step that records the write is inserted in the same transaction; "retry from
    scratch" keeps those steps. One compile check in a scratch project with at most
    `latex.autofix_iterations` (default 1) AI fixes. "Da smistare" stays for unsure
    placements; assigning from it writes directly. *Alternative:* always best guess.
62. **Grouping by folders**, not by a model call: one chapter per folder; at the
    root one per PDF/Markdown file and one for loose photos.
63. **Chat edits are shown as an inline diff in the editor** (CodeMirror unified
    merge view) and written only on *Accetta*; the change is stored on the reply
    message, a new message discards a pending one, and edits are re-applied if the
    file changed meanwhile. *Alternative:* apply directly without a look.
64. **Publishing ON/OFF, always the latest version.** One `Publication` row per
    course, replaced on every build. A worker loop rebuilds published courses whose
    `updated_at` is newer than the last build (`publish_requested_at`) after 2 minutes
    of quiet; a failed build keeps the previous PDF online and isn't retried until
    something changes. *Alternative:* a snapshot per click.
65. **No privacy features beyond a disclaimer**; the gateway (`egress/gate.py`) still
    centralises provider calls, fallbacks, the semaphore and a cost log (metadata
    only, no payload copies). Nonce fencing of uploaded content stays (prompt
    injection defence).

## Study text from the class notes

The faithful conversion of #58 read like the slides themselves. The import now
writes a text to study from, with the student's class notes as its backbone.
This supersedes the "faithful conversion" part of #58 (the reading step stays,
as the input of the writing step) and #62's root rule.

66. **The class notes (`.md`/`.txt`) are the backbone of the text.** A writing step
    (`pipeline/compose.py`, prompt `notes.compose`) turns notes + material into
    prose: the notes' order and points, completed with the material's definitions,
    formulas, derivations, examples and useful pictures; compact, but no concept
    lost. Without notes the material is summarised the same way. The reading step
    still converts the material faithfully first, so nothing is lost before the
    writer sees it and formulas stay exact. *Alternative:* summarise while reading
    (one call less per unit, but each unit would be condensed without seeing the
    notes, and the notes couldn't give the structure).
67. **Long texts are written in parts, in parallel**: slices of the notes (cut at
    headings) each with the whole material, or its most relevant sections beyond
    150k characters (word overlap); without notes, slices of the material (cut at
    sections, never inside an environment). The number of parts comes from the
    expected length against the output budget; a reply cut off splits its part.
68. **The upload asks when there are no notes.** `finish` answers 409 `no_notes`
    unless `without_notes` is set (zips are looked into); the upload stays open, so
    the notes can be added to it. Quick uploads from the phone are exempt: their
    photos are the notes.
69. **Grouping pairs notes with their slides**: at the root, one notes file takes
    every file; several notes files each take the PDFs whose names match (shared
    words, lecture numbers must agree); pictures in `img/`, `figures/`, … belong to
    their parent folder. The text is written in the course's language, else the
    notes', else the material's.


## AI workspace (no LaTeX editing in the UI)

The app is used by a student, not a LaTeX author: the user reads a draft and works
with an assistant that can touch everything. API contract in `docs/AI-WORKSPACE.md`.

70. **The UI has no LaTeX editor.** CodeMirror, the file tree, diagnostics, SyncTeX and
    the inline diff bar are gone. LaTeX stays the storage format (public PDF, `.tex`
    download, TikZ, the existing import pipeline), so nothing had to be migrated.
    *Alternative:* Markdown as the canonical format (fast preview for free, but the import
    pipeline, the migration and every test would change for no user-visible gain).
71. **The draft is HTML rendered by pandoc, not a PDF.** `services/preview.py`: the chapter
    source is annotated with line markers, converted (`pandoc -f latex -t html --mathjax`,
    ~30–100 ms) and post-processed by an allow-list sanitizer: blocks carry `data-line`,
    maths keeps its TeX (`data-tex`, KaTeX in the browser), theorem boxes / review notes /
    pictures / placeholders get classes. TikZ drawings are placeholders. The real PDF is
    compiled on demand and for publishing. *Alternative:* a lighter, per-chapter PDF build
    (still seconds per change, and no way to map a selection back to the source).
72. **The assistant is an agent with tools, provider-neutral.** Tool calling is added to
    the gateway and the Anthropic, OpenAI-compatible and Gemini adapters (`ToolSpec`,
    `tool_call` / `tool_result` parts, streamed). The tools (`pipeline/agent_tools.py`)
    read the whole course (files, sources, page images) and change all of it, including
    `main.tex` (its chapter list stays managed), the preamble and chapters. This replaces
    the one-shot chat that saw one file and could not touch `main.tex` or add chapters.
    *Alternative:* a text protocol for "edits" (works with any model, but fragile and
    limited to one round trip).
73. **Changes are applied immediately; the safety net is undo of the turn.** The first write
    of a turn snapshots the course (files with blobs, chapters, preamble); the change card
    has Annulla, which restores it, and is refused when those files changed again (undo
    newest first). It's the only history: no revision list. *Alternative:* diff + Accetta
    (the old flow: one click per change, which is what "unlimited power" removes).
74. **A turn runs in the background and its events are replayable.** `POST messages` starts
    it and returns; `GET replies/{id}/events` replays and follows (`text`, `tool`,
    `tool_done`, `change`, `done`, `error`). Closing the tab doesn't stop it; one turn per
    course; `agent_max_steps` model rounds (default 40). After a server restart an unfinished
    reply is marked as interrupted. *Alternative:* stream inside the POST (a dropped
    connection would leave half-applied edits with no record).
75. **Selecting text is the main way to ask.** The draft maps a selection to
    `{chapter_id, from_line, to_line, text}`; the assistant finds it with `grep`, so it
    works even where the block map is coarse. One-click actions send fixed prompts
    (explain → mode `explain`, no writing tools).
76. **Document feedback is a structured review.** Mode `review` (read-only tools) ends with a
    `review` block (verdict, score, strengths, issues with a ready-made `fix` prompt);
    the course page shows the latest one (134), marked stale when the course changed since.
77. **The LaTeX source is downloadable in both views.** Working version: `source.zip` built on
    demand. Public: the publish job stores the zip of the published project
    (`\lectapublish` set, so review notes stay hidden) next to the PDF; courses published
    before get one automatic rebuild.
78. **Taking notes in class is a first-class workspace, and it is the import's input.** A *lesson* is a PDF of
    slides plus what the student writes on it while the lecturer talks: Markdown notes next to each slide and
    pen strokes over it (Xournal++ style, for mouse, stylus and finger). Generating the text hands the lesson to the
    existing `ingest` job, so grouping, reading, writing, placement and the compile check are unchanged (one
    group per lesson). *Alternative:* a separate note-taking app that exports a `.md` (loses the link between a
    note and its slide, and the handwriting).
79. **Ink is stored as data, not as an image.** Strokes `{t, c, w, p: [x, y, pressure…]}` in units of the page's
    width, per page (JSONB), so any zoom/screen fits, the server can draw the same strokes on the PDF
    (PyMuPDF: annotated download, pictures for the model) and undo/erase work on strokes. *Alternative:* a
    bitmap layer per page (no erasing of single strokes, resolution-bound, heavier).
80. **The model sees the slide with the handwriting, and the notes carry the slide numbers.** Only slides
    that have ink are sent as a picture (with the strokes drawn on); the notes file has a `## Slide N` section
    per slide, the reading step marks slides with `% slide N` comments and the writing prompt pairs them
    (and never mentions the numbers). That is the "strong bond" between the two, at no extra call.
81. **A lesson is snapshotted when the text is generated.** The job works on a copy (blob) of the pages, so
    writing during the import cannot change what is being read, and a retry after a restart reads the same
    thing. The lesson's files (annotated pictures, notes `.md`, handwritten pages) are created by the job's first
    step, not by the request, so the button answers at once.
82. **Saving is automatic, on demand, and tolerant of a bad connection.** Edits apply on screen at once and are
    mirrored in `localStorage`; every minute, on Ctrl+S (which replaces the browser's "save page", also while
    typing), when the tab is hidden and before structural changes, the unsaved pages are sent (`PUT …/pages/{id}`
    replaces only the fields sent). Failures are kept in memory, retried with backoff, and restored on the next
    visit if the server's page did not change (its `version`). Last write wins (one user).
83. **Finger scrolls, pen writes.** On touch screens `touch-action: none` is needed for the pen to draw, so the
    editor scrolls by hand when a finger drags (unless "Dito scrive"), for the whole scroller in one place
    (`lessons/gestures.ts`, which keeps the finger's events from the drawing surface). Palm rejection first ignored touches
    for ~1.2 s after a pen was *seen*, hovering included: with the pen held near the screen the finger did nothing, and
    switching to scroll felt slow. Now a touch is a palm only while the pen touches the screen, 0.3 s after it lifted, or
    when the contact is wide; a palm that lands first and scrolls is caught when the pen lands (the scroll is undone), and
    a finger has to move 8 px before the page follows, so a palm settling down does not scroll. The stylus' eraser end
    erases whatever tool is selected. The contact's size counts only while the pen is in use (lifted under 10 s ago):
    Chromium on Linux reports a touchscreen's raw units as the contact size, so every fingertip looked like a palm and a
    finger could not scroll at all, while Firefox (no size reported) worked.
84. **Guidelines are per subject and asked at generation time.** `courses.guidelines` (empty = automatic). Every
    generation into a chosen subject shows them (prefilled) with a notice when there are none, so the choice is
    conscious but never blocks; «ricorda» keeps them. They travel in the job's payload (so a run is
    reproducible) and fall back to the course's for imports that say nothing. An upload with no subject chosen
    cannot ask (the target is decided after the text is written).
85. **The default writing style is fixed in the prompt, guidelines win over it** (pictures amended by 139). Concise but clear text, tables
    (`tabular` + booktabs) for anything listing items with shared attributes or categories, and small pictures
    beside the text that explains them. One vocabulary of three picture commands, defined in the template and in
    `COMPAT_TAIL` (for courses with their own preamble): `\lectaimage[caption]{img}` (small, alone),
    `\lectaimagewithtext[caption]{img}{text}` (small, with its explanation beside it) and
    `\lectaimagepair{cap 1}{img 1}{cap 2}{img 2}`. An empty image name leaves the text alone, which is how the
    import drops a repeated or unknown picture without breaking the command.
86. **Tables show up as tables in the PDF.** Text written without booktabs rules was typeset as loose lines while the
    draft drew a grid. When the PDF is built (`projects.materialize`) every `tabular`/`tabularx` without rules
    (`\hline`, booktabs, `|` in the spec) gets `\toprule`/`\bottomrule` and `\noindent` on the lines it already uses
    (`services/tables`); the stored chapter and the source download are untouched. The draft shows the same booktabs
    look (rule above, under the header, below; no grid). The PDF is compiled on request or when published, never as
    part of editing.
87. **The draft must not lose or distort what the PDF shows.** The HTML draft is a pandoc conversion, so a macro it
    does not know silently vanishes, text included (this is how whole `\lectaimagewithtext` blocks disappeared
    from a chapter). The three picture commands are therefore parsed in one place (`services/latexmacros`, used by
    the import, the draft and the plain-text extraction) and the draft draws them with the limits of the course's own
    definitions in its preamble (`preview.image_limits`: widest, tallest, as the PDF typesets them), via CSS variables
    and container units. Unknown macros of a custom preamble are still dropped by pandoc: extend the vocabulary rather
    than relying on `\newcommand` expansion.
88. **One history for undo.** The lesson editor's Ctrl+Z was split: strokes had the app's undo, the text the text field's own,
    so after writing and then drawing it undid the text. All of it is now one stack in the order things were done
    (`useLesson`): strokes, erasing, typed notes and removed pages. Notes are kept as small patches
    (`lessons/history.ts`: start, text cut, text put) and typing is merged into one step while the pauses are under a second
    and each edit is small (a paste is a step of its own). Removing a page is undoable because the page comes back with its
    **own id** (`POST …/pages/restore`; the id must have been handed out by the sequence already and not be taken), so the rest
    of the history still points at it. Undo and redo run one after the other because restoring asks the server.
89. **Share links are bearer secrets in the address, with two modes.** `lesson_shares`: a 192-bit token per lesson and mode
    (read | write), shown to the owner as `/s/<token>`, revoked by deleting the row (and gone with the lesson). The public routes
    mirror the owner's (`/api/public/lesson/{token}/…`) so one editor serves both; only the token decides what is allowed
    (a read link gets 403 on any write), and none of the owner's side (guidelines, chapter, generating, sharing, renaming,
    deleting) is reachable. Several people editing are reconciled by **polling** (`POST …/sync` with the versions the caller
    has: the new order and the pages whose version differs): a page the user has unsaved work on is never replaced, and a save
    replaces the whole notes/strokes of that page (last save wins), accepted for a handful of classmates. The pages are kept
    out of search engines (noindex) and the site's referrer policy keeps the token from leaving it.
90. **Passkeys are a way in, not a second factor on top.** WebAuthn through `webauthn` (py_webauthn): registration asks for a
    discoverable credential with user verification (so the sign-in page needs no username and works with Bitwarden or any
    manager), no attestation. Signing in with one skips the password **and** the TOTP code, since a verified passkey is
    possession + inherence/knowledge by itself; the password remains as the fallback (nothing to lock oneself out with).
    The relying party is the host the browser is on: the `Origin` header must match the request's `Host` (so another site cannot
    start a ceremony), the challenge is kept in memory, single use, five minutes (one backend process, like the rate limiters).
    Unknown, unverified, replayed or wrong-origin answers are the same 401 and count as login failures.
91. **The product is called Lecta, and the LaTeX names moved with it.** The macros the stored text uses (`\lectaimage`,
    `\lectaimagewithtext`, `\lectaimagepair`, `\lectafigure`, and the build-time `\lectapublish`, `\lectalang`, …), the
    managed block of `main.tex` (`% lecta:chapters:begin/end`) and the lesson blocks (`% ==== Lecta: lezione N`) are part of
    the stored projects, so migration `0017` rewrites them instead of the app understanding both spellings: every text file
    of a course becomes a new blob (the old one stays on disk), the undo snapshots of the assistant's answers follow the
    new hashes (undo compares the snapshot with the current files by hash and would otherwise refuse), the chapter index
    follows too (nothing is re-indexed), and every other text/JSON column (preambles, prompts, settings, import staging,
    job results) gets the same rewrite. It matches macro and marker forms only: «appunti» as a word, file names such as
    `appunti.jpg` and a course called «Appunti di Fisica» are left alone. The migration is not reversible.
92. **Moving an installation to the Lecta name is a restore, not an in-place rename.** The compose project name prefixes
    every volume and the database and its role carry the name, so renaming in place would either orphan the data or need
    `ALTER ROLE`/volume copies on a stopped Postgres. The migration script (since removed, see git history) instead took the backup the app already
    knows how to take and restores it into a fresh `lecta` stack with `scripts/restore.sh` (the restored secrets carry the
    database password; `pg_restore --no-owner` puts the objects under the new role), so the same path is what gets
    rehearsed and what runs. Migrations 0016/0017 then rewrite the data on the first boot. The old containers and volumes
    are never deleted by the script (the way back); the old frontend is stopped first, and if anything fails before the new
    stack starts, the containers it stopped are started again. Browsers keep their remembered settings (`theme.js` copies
    `appunti.*` / `appunti:*` localStorage keys to `lecta.*` / `lecta:*` once) but sign in again, because the session cookie
    changed name. `backups/` is now git-ignored.
93. **The frontend container is named `lecta-frontend`** (`container_name`), because the project prefix plus the service
    name gave `lecta-lecta-frontend-1`. The service keeps its name: Compose adds it as a DNS alias on `webnet`, and a
    generic `frontend` could clash with another stack there. A fixed name means two copies of the stack cannot run side
    by side, so `scripts/smoke.override.yml` gives the isolated test copy `lecta-smoke-frontend`. *Alternative:* a service
    called `frontend` with a `lecta-frontend` network alias (leaves a `frontend` alias on the shared network).
94. **The draft is typeset by the real LaTeX, block by block, instead of pandoc HTML** (replaces 71 and 87). The HTML
    draft kept drifting from the PDF (custom macros dropped, TikZ as placeholders, tables, numbering, references). Now a
    chapter is split into blocks (`services/blocks`: paragraphs, headings, whole environments, never inside braces,
    environments or verbatim) and one engine run of a wrapper document (`services/draft`: the course's `main.tex`
    preamble, each block from its own file on its own page, page styles off) typesets them; `mutool` turns the pages into
    SVG cropped to the ink, sized against the text width so every block shares one scale. Blocks are cached as
    *variants*: their text and inputs (pictures, figures, the values of the labels they cite, preamble) plus the counter
    state they started from and the one they left. Python walks the chain to see whether anything is missing; the wrapper
    walks it again in TeX with the real counters and skips every block whose cached start state matches, so an edit
    typesets that block and the numbered blocks after it, and a block that changes and prints no counter (most
    paragraphs) fits any state. Labels are fed from the aux of earlier runs; when a run changes one, a second pass
    typesets the blocks that cite it. With pdflatex the preamble is precompiled once with mylatexformat (~0.5 s instead
    of ~1.6 s per run with TikZ & co.). Selection is per block (click, Shift+click) and sends the blocks' LaTeX.
    *Alternatives:* a per-section PDF in pdf.js with SyncTeX (bigger units, slower, fake page breaks); pandoc HTML with
    LaTeX-rendered islands for what it gets wrong (the prose would still not look like the PDF). *Costs:* text in the
    draft is pictures (not selectable as text, and small on a phone), and the first view of a course typesets every
    chapter (a couple of seconds each).
113. **A block of the draft can be written by hand, in place** (amends 70). A double click (or F2) on a block turns it
     into a text box holding its LaTeX; whatever is written replaces the block's lines in the chapter (`PUT
     …/chapters/{id}/block`), empty removes it, blank lines make new paragraphs. Small fixes and a sentence of one's own
     no longer need a round trip through the assistant. The write carries the block as it was shown and is refused if
     those lines changed meanwhile (the assistant, an import), and it answers with the chapter typeset again, so the
     block shows up at once. Still no editor of whole files: the unit is the block the draft already shows.
     *Alternatives:* a plain-text box whose text is escaped (no formulas, and every existing block would need its LaTeX
     turned back into text); editing the whole chapter file (the CodeMirror editor that 70 removed).

## A simpler interface (#17)

95. **Every place is reached one way.** The sidebar lists only the places of work (Materie, Lezioni, Mappa; see 133–135) and the
    subjects; the Home opens from the «Lecta» title like on most sites, search is the bar at the top (on a phone, the
    lens in the top bar), Attività and Impostazioni are in the user menu. The phone's bottom bar has no Home either.
    *Why:* the same link in two places made the sidebar long and the app harder to read.
96. **Material comes in from the lessons only.** The upload page (`/admin/upload`), the phone page (`/admin/quick`) and
    `POST /api/uploads…` are gone: almost always the material belonged to the subject already open, and a lesson always
    has its subject, so the import never has to guess the course. The import keeps its `Upload` rows (a lesson makes one,
    `via = "lesson"`), the source files and the manifest. The phone's home-screen icon opens the subjects (135).
97. **No «Da smistare».** With material coming only from lessons the course is always known, so placement only chooses
    among the chapters of that course or starts a new one; nothing is left in an inbox. The inbox page and API, the
    `inbox.assign` job, the «new course from the inbox» path, the confidence threshold and the `inbox_items` table
    (migration `0019`, which logs how many open items it drops) are gone. *Why:* an inbox only made sense for material
    without a course, which no longer exists.
98. **A course opens on its page, not in its text.** `/admin/courses/{id}` shows the lessons of the course and the
    chapters of its text, with publishing, downloads and settings; the workspace (draft, outline, assistant) moved to
    `/admin/courses/{id}/testo`. Links that want the text (a chapter, the assistant, a question) go there directly
    (`lib/links.ts`), and an old course link with `?chapter`, `?chat` or `?ask` is sent on to it. *Why:* a course is
    made of lessons and of the text that comes out of them; opening straight into the draft hid the lessons.
99. **The import takes only what a lesson gives it** (replaces 62, 68 and 69). The extraction reads a PDF, the notes and
    the pages written by hand; a lesson is one group. Zip unpacking (with its zip-slip and zip-bomb guards), photo
    straightening (OpenCV), HEIC, grouping by folders and file names, and the Markdown images looked up among uploaded
    files are gone, with their settings and dependencies, and `source_files` loses `parent_id` and `folder` (migration
    `0020`); the import tests start from a lesson. *Why:* since 96 nothing
    fed those paths, and the zips were the most delicate code to keep safe.

## A simpler public site (#38)

100. **The public reader shows the document only** (narrows 56). The presentation mode (one page at a time, keyboard,
     fullscreen) and its «Presentazione» buttons are gone; an old `?mode=slides` link opens the document and loses the
     parameter. *Why:* the published text is read, not projected, and fewer buttons confuse the reader less.
101. **One «Scarica» menu for the downloads.** On the public Home a course has only «Leggi» and «Scarica ▾»; in the
     reader the same menu (PDF, LaTeX source, and the PDF of the chapter being read) replaces the two download buttons
     and the «Download» list under the index. It is a `<details>` (`DownloadMenu.tsx`), so it works without
     JavaScript; `Public.astro` closes it on an outside click, Escape and a pick. In the admin, the course page has
     the same «Scarica ▾» as its text (LaTeX source, PDF compiled now or, for a reader, the latest one).
102. **No «Scarica tutto (ZIP)».** The public Home loses the link and `/api/public/courses.zip` is gone (it served only
     that link): every course downloads from its own «Scarica» menu.

## Laboratories (#24)

103. **A laboratory is a section of its lesson, apart from the course text.** One lab per lesson (`labs.lesson_id` unique,
     deleted with the lesson); every lab has its theory lesson, and the lesson leads to its lab. What is written in the lab
     (comments, notes, edited files) never goes into the chapters by default: it is a different kind of material, read next
     to the code. Bringing chosen comments into the notes is an idea for later (#60). A lab is always private and is never
     published (#59, dropped). *Why:* the student wants the code and its explanations together, not scattered through prose.
104. **Lab files are never executed.** There is no runner of any kind; text is shown as text and every download is an
     attachment with `nosniff` and a sandbox CSP, typed from the file's bytes (only PDFs and pictures keep their own type).
     An uploaded HTML or SVG page is source code. *Why:* the files come from anywhere (the lecturer, classmates) and Lecta
     sits on a public host; showing them must never be a way to run them.
105. **The lab has its own assistant, on the same turn.** The course assistant's loop was split (`agent._drive` runs a turn on
     a «bench» its caller prepares) so the lab gets its own prompt, tools and undo without a second loop: it reads the lab,
     the theory lesson and its chapter, edits only the lab's text files, and adds comments only when the user asks. Its
     conversations belong to the lab (`chat_sessions.lab_id`) and a lab turn does not block the course's assistant. *Why:*
     a lab needs explanations of code next to the code, and the student's comments are theirs unless they ask for help.
106. **Zooming the lesson previews with a transform and applies it once.** The zoom is the width of the pages (`--zoom`), so
     changing it lays out every row again and redraws the slides: at every frame of a pinch that would stutter. While two
     fingers (or Ctrl + wheel) move, the pages are only scaled and moved on screen (`transform` on `.les-pages`); when they
     are lifted the zoom is applied (React, synchronously) and the scroll is set so that the point of the slide that was under
     the fingers is under them again (anchored to that slide, since gaps and notes do not scale). Every row takes its new
     height in that same commit: the rows measure their width in a layout effect keyed on the zoom (not a frame later, from
     their `ResizeObserver`) and the notes wrap again there, so the rows above cannot push the anchor away afterwards, not
     even when the next pinch begins at once; the anchor is still put back at every later change of a row's size until the
     rows settle or the user touches the pages. Where the scroll cannot follow (the first or last page, or pages zoomed out
     narrower than the editor, which are centred) the zooming pages are shown where they will be able to go
     (`reachable`), not under the fingers, so lifting them moves nothing. Canvases are sized by their
     box (CSS), so the old picture stretches until the new one is drawn, and never get more than 8 M pixels, which at 300 %
     lowers their density instead of taking hundreds of MB per page. A slide is never blank: every page gets a small picture
     (480 px wide JPEG, an object URL; made from its first sharp drawing, or in the background nearest first while nothing
     sharp is being drawn) shown under the canvas while that is empty. While the fingers move the pages neither draw nor free
     their slides (what comes near waits for the zoom to be applied), and after a zoom a page is drawn again at the new size
     only once the zoom has settled (120 ms in view, 450 ms away), so zooming fast draws each page once. The zoom is continuous now (`lecta:lesson:scale`), the
     buttons step from wherever a pinch left it.
107. **Selected strokes are moved by replacing them.** The select tool picks strokes by identity (the editor keeps the stroke
     objects, not their indices, so a selection survives others being added or erased) and a move puts a moved copy in each
     one's place; the history keeps the pairs (`move`: from → to), so undo swaps them back and nothing else on the page moves.
     The rectangle takes only the strokes it **encloses** (as in Xournal++), so selecting the writing inside a hand-drawn box
     does not take the box. Deleting the selection is an ordinary erase (one step). Moves are kept on the page, since the server
     draws the strokes on the slide and anything off it would be lost in the annotated PDF. Scaling with the corner handles is the same
     replacement (`move` in the history): the points and the widths are multiplied, never a picture of them, so a stroke made
     bigger is as sharp as one drawn at that size, and the PDF gets the same vectors. The sides' handles stretch one way and the turn button
     turns around the box's middle with the same replacement; a width grows with the area (the square root of the two
     factors), so a turn keeps it. A turn that takes the selection past an edge moves it back onto the page.
109. **Typed text on a page is an item of the ink.** A text is `{t: "text", c, w: font size, p: [x, y, 0], s}` in the page's
     ink list, not a field of its own: selecting, moving, scaling (the font size is scaled like a width), erasing, undo,
     saving, following others' edits and the annotated PDF all work on it as they are. It is typed in a real text field
     placed over the page with the same font, size and line height, and the canvas draws its baseline where that field
     shows it (measured from the font), so closing the field moves nothing. The server writes it with Helvetica at the same
     place. A text stretched (or turned) keeps its font size in `w` and the rest of the map in `m`, a matrix of area 1
     around its top-left corner that the canvas, the text field (a CSS transform) and the PDF (PyMuPDF's `morph`) apply
     alike; an upright, unstretched text has none. *Alternative:* text as an annotation layer of its own (a second list,
     every tool taught about it).

## Assistant

112. **A lab's comments reach the text as class notes, the code only when a comment needs it (#60).** The lab stays apart from
     the theory (103), but what the student wrote on its files is often the explanation the lecturer gave aloud. So, when asked
     in «Integra appunti», every comment travels as the last section of the lesson's notes, with the code it sits on so the
     model can understand it, and the writing prompt places each one by topic and quotes code only when the comment is
     strictly about it and meaningless without it. *Alternatives:* choosing comments one by one in the lab (more clicks for
     a rare need); always quoting the code (pages of listings in a study text).
111. **The lesson's assistant is a one-shot popup on the slide, not a conversation beside the pages.** During and after a
     lecture the question is about one slide: a small popup under a button on the slide's corner keeps the slide in view,
     costs no room for the notes and leaves the top bar alone, where the side panel took a third of the screen and a scope
     pill had to say which page it meant. One question, one answer, replaced by the next; so the earlier turns are not
     sent with a question (each one already carries the pictures and the whole lesson; history only added cost and the
     wrong slide's context). *Alternatives:* the side panel with the conversation (#64, replaced); a thread per page
     (more to keep and show, little gain over asking again).
110. **A question about a slide carries the pictures of the pages around it, and the rest of the lesson as text (#64).**
     A derivation on a slide usually starts a slide or two earlier and its notation is defined further back, and slide text
     extracted from a PDF garbles formulas: so the pages from ten before to ten after the asked one go with every question as
     pictures (with the student's strokes, since what was circled or written in the margin is often the doubt), and every
     page's slide text and typed notes go in the prompt. Pages further away are a `view_page` call. Nothing is cached by the
     providers here, so the pictures are sent again with each question: 21 pictures (about 15–20k tokens) bound the cost
     whatever the length of the lesson. The assistant only explains; bringing an answer into the notes is the student's
     choice. *Alternatives:* every page as a picture (cost grows with the lesson, and providers cap the pictures per
     request); text only (formulas unreadable).
108. **A picture the import left out is taken back by the assistant, not by loosening the filters (#61).** The import's
     decoration filters (logos, repeated theme graphics, header/footer pictures, pictures too small or too large) stay as
     they are: they drop far more junk than figures. When a figure is missing, the course assistant looks at the page,
     which lists every picture on it computed afresh from the PDF without those filters, and saves the one asked for (or
     a region it chooses, or the whole page) into `images/`. The list is recomputed on demand rather than read from the
     import's records, so it does not depend on what an import kept and numbers the same regions on every call. *Why:* only the student knows which dropped picture matters; a tool on request costs nothing when unused and
     never puts a logo in the notes by itself.

## Più utenti (#69)

114. **The single admin account becomes a table of users with a role, and nobody is ever deleted by disabling (#70).**
     `admin_user` is renamed `users` (passkeys and sessions keep pointing at it), the existing account becomes the admin,
     and each user has a role (`viewer`, `editor`, `admin`, each able to do what the ones before it can) and a
     `disabled_at`: a disabled user can't sign in and their sessions stop working, but their content stays. The password
     is optional, since invited users sign in only with passkeys. Password login looks the user up by username and
     verifies against a fixed hash when the user is unknown, passwordless or disabled, so the answer takes as long and
     says the same. Setup is needed until an admin exists, and two setups at once can't both create one. The CLI commands
     act on the only admin, or on `--user NAME`. *Alternatives:* a separate table for invited users (two kinds of account
     for sessions, passkeys and ownership to tell apart); deleting users (their courses would go too, or lose their owner).
115. **Every private route has an access level, and a table in the tests lists them all (#71).** The guard still only
     asks for an active session; each route then depends on its level: the user's own account for anyone, content read
     by everyone and written by editors (one dependency that looks at the method), and admin-only settings, providers,
     prompts, costs, publishing, lesson share links and diagnostics. The global LaTeX template is readable by editors,
     who override it per course. Signed in but below the level is 403; anonymous stays 404 (8). `tests/test_access.py`
     holds the route-by-method table and fails on any route not in it, so a new route's level is always a choice
     made on purpose. *Alternatives:* a role check inside each endpoint (easy to forget, nothing to test against); a
     separate router per level (content routers would split in two along the method).
116. **Every course has an owner, and one helper decides who reads and changes it (#72).** `courses.owner_id` is
     whoever created the course (existing courses become the admin's; a user who owns courses can't be deleted).
     `security/access.py` reads: owner, admins, viewers, and anybody signed in when the course is published; changes:
     the owner (if still an editor) and admins. A course that can't be read answers 404 like an unknown one, so an
     editor can't probe what others have; one that can be read but not changed answers 403. The content routers
     depend on `access`, which checks the `{course_id}` of any route before its body is read, so a new route under a
     course can't skip the check; lists (`/courses`, `/tree`) are filtered the same way, and each course says its owner
     and whether the user can change it. Course slugs stay unique across users, since public URLs are
     `/courses/<slug>`. *Alternatives:* a check inside each endpoint only (a forgotten one is a leak, and a
     malformed body would answer 422 before it); per-user slugs (public URLs would need the user).
117. **Lessons, labs and what the imports read stay with the course's owner, even when the course is published (#73).**
     Publishing makes a course's text public, not the slides, notes, pen strokes and lab files it was written from: so
     these are *private* content (`private_access`): the owner, admins and viewers read them, the owner and admins
     change them, and another editor gets 404 whatever the course's state. Every path parameter that names a lesson, a
     source file, an import's page or figure, or an import leads to its course and is checked before the route runs;
     material whose course was deleted is left to admins and viewers. Lesson share links stay with the admins (115).
     *Alternative:* opening lessons with the published course (a classmate's notes and slides would be readable).
118. **Jobs, search, the home page and the assistant's retrieval see only what the user may (#74).** A job records who
     started it (`jobs.user_id`; existing jobs were the admin's, automatic republishing has none): it is seen by them, by
     its course's owner, and by admins and viewers, and cancelled, retried or deleted by them and the admins; bulk
     deleting removes only those. `/dashboard`, `/search`, `/concepts` and `/export` are limited to the readable
     courses (sources only of one's own). Retrieval (`services/retrieval.py`, `semantic.py`) no longer has an "every
     course" mode: each caller names the courses to look in (the import's course, the assistant's course), so one
     user's notes can't reach another user's import or assistant. *Alternative:* filtering retrieval results after the
     fact (an unfiltered search is one forgotten filter away from a leak).
119. **A conversation with the assistant is its author's, and every AI call records its user (#75).**
     `chat_sessions.user_id` (existing ones were the admin's): a user lists and opens only their own conversations, an
     admin everybody's with the author's name; the latest review and the home page's AI activity follow the same rule.
     Asking the assistant needs the right to change the course (a viewer or another editor gets 403), so an editor's
     assistant never works on someone else's text. `audit_log.user_id` is taken, when the call starts, from the
     conversation or the job the call is for; the costs page adds a «Per utente» split when more than one user spent.
     «Non capita» marks and the last open page are each user's too (137). *Alternative:* conversations shared
     by everybody who can read the course (one user's questions are not another's business).
120. **New accounts come only from invite links, and an invited account has only passkeys (#76).** An admin creates
     an invite with a role and an optional note (`POST /api/invites`); the link `/invito/<token>` is shown once (only
     the token's sha256 is stored, like session tokens), expires after seven days and can be revoked while unused. The
     public `/api/invite/{token}` routes (the only public prefix besides `/api/public/`; `/api/invites` stays admin-only)
     tell the role, start the passkey ceremony for the username the person picks (not consuming the link; the answer is
     bound to that invite and username) and accept it: one transaction consumes the invite with a conditional `UPDATE …
     WHERE used_at IS NULL AND expires_at > now() RETURNING`, so two browsers racing on one link make one account, then
     creates the user without a password and with the invite's role, stores the passkey and signs in. A taken username
     rolls everything back and leaves the link usable. Unknown, used and expired tokens are 404 and count as failed
     sign-ins, so tokens can't be guessed. A user without a password can't remove their last passkey (409), nor set up
     TOTP. *Alternatives:* consuming the link when the ceremony starts (a cancelled passkey prompt would waste it); a
     password for invited users too (one more secret to leak, and the passkey is already two factors).
121. **The invite page `/invito/<token>` is a sign-in page, and a bad link is just a 404 (#77).** The page asks the
     backend about the token while rendering: an unknown, used, revoked or expired link renders the generic 404 page,
     exactly like an address that doesn't exist, so the page never tells whether a token ever existed. A good one shows
     the role and the admin's note, asks for a username (the setup's pattern) and «Crea la passkey» runs the ceremony
     and lands in `/admin`, signed in; a taken username or a cancelled passkey prompt is said on the page and the link
     stays usable. The page works signed out; opened by someone already signed in, it says so and accepting signs in
     the new account instead (the link may be meant for someone else's browser, but refusing would only make the person
     sign out first). It is never cached and kept out of search engines. The roles are called **Lettore** (viewer),
     **Autore** (editor) and **Amministratore** (admin) everywhere in the UI (`frontend/src/lib/roles.ts`).
     *Alternatives:* a page explaining that the link expired or was used (tells a guesser which tokens were real);
     «Editor» for the middle role (an English word, and it reads like the editing tool rather than a person).
122. **Settings → «Utenti»: admins invite, change roles, disable and delete; the last active admin always stays (#78).**
     The section makes invite links (role and note; the full link is shown once with a copy button), lists and revokes
     the pending ones, and lists the users with role, creation, last seen (latest session activity), passkeys, courses
     and the «solo passkey» and «disattivato» badges. A new role counts from the user's next request (the role is read
     with the session). Disabling drops the user's sessions and refuses every sign-in until re-enabled; «Esci ovunque»
     only drops the sessions. Deleting a user who owns courses hands them to another user first (138); their
     passkeys, sessions and conversations go with them, their jobs and invites keep a blank user. Demoting,
     disabling or deleting the last active (not disabled) admin is a 409, checked under a Postgres transaction-level
     advisory lock so two admins demoting each other at once leave one. An admin may demote or disable themselves when
     another active admin remains (disabling signs them out), but **never delete their own account**: someone else does
     it, so a slip can't remove the account that is acting. *Alternatives:* a row lock on the admins (doesn't see a
     user becoming admin at the same time); allowing self-delete (an irreversible click on oneself for no real need).
123. **A recovery link gives a new passkey to a user who lost theirs, and signs out their other browsers (#79).** An
     admin makes it from «Utenti» (`POST /api/users/{id}/recovery`): an invite row bound to the user (`user_id`, their
     role), shown once, seven days, single use; a new one replaces the user's earlier pending link, and it is listed
     among the pending invites as «Recupero di <username>» and revoked the same way. A disabled user gets none (409),
     and disabling drops the pending one. The same public routes serve it: `GET /api/invite/{token}` says `recovery`
     and the username, the ceremony asks no username (the user's own handle, their remaining passkeys excluded), and
     accepting consumes the link like an invite, then, under a lock on the user, checks they still exist and are
     enabled (otherwise 404, the link stays unused), adds the passkey, **deletes all the user's sessions** and signs this
     browser in. Signing out the others is the point: the lost device may still hold a session, and whoever asked for
     the link can't use it to remove it. The user's other passkeys and password stay (the admin or the user removes a
     lost passkey from the settings). *Alternatives:* replacing all the user's passkeys (would also drop a working
     password manager one); keeping the other sessions (a stolen phone would stay signed in).
124. **Admin pages are a 404 for the other roles, and the menus hide what the role can't use (#80).** `/api/auth/me`
     also returns `role`, `user_id` and `has_password`; the middleware puts it in `Astro.locals.auth` and the pages pass
     the role to their islands as a prop (`frontend/src/lib/roles.ts`: `Me`, `isAdmin`, `canCreate`), so the first
     render is already right. A page is admin-only when its API is (`tests/test_access.py`): the AI costs and call log
     (`/admin/audit`, which leads to Settings → «AI e costi») answers the generic 404 to editors and viewers, like an
     unknown address. The admin-only settings sections (Utenti, Sito, Provider, Modelli, Prompt, AI e costi, LaTeX,
     Indice ed embeddings, File) are tabs of `/admin/settings` behind a URL hash, which the server never sees: the page
     leaves them out for the other roles and their hash opens Account. Everyone keeps Account (passkeys and sessions;
     password and 2FA only for users who have a password) and Backup (the export of the courses they can read; the
     server backup instructions only for admins). Viewers see no «Nuova materia» or «Nuova lezione» and «Prendi
     appunti a lezione» (sidebar, home and course pages); an editor's new lesson offers
     only the courses they may change. The controls inside a course, a lesson or a lab follow its `can_write` instead
     (#81–#83). Hiding is only courtesy: every call is checked by the backend, which answers 403 anyway. *Alternatives:*
     a page per settings section (`/admin/settings/providers`) so that each could be a server 404 (breaks every link and
     bookmark to the hashes for no gain in safety); greying entries out (shows people what they can't have).
125. **A course the user may not change opens read-only, and someone else's course says whose it is (#81).** The UI
     follows the course's `can_write` (from `/api/courses/{id}`, `/api/tree`, the home page), not the role: a viewer,
     or an editor on another editor's published course, gets the course page and its text to read. Gone are the
     assistant (button, panel, deep links `?chat`/`?ask`, and its conversations aren't even loaded), picking blocks and
     writing in place (a click or double click on the draft does nothing), the chapter menu and «Aggiungi capitolo»,
     the course settings (so the editor-level preamble template is never fetched), «Nuova lezione» and compiling: the
     PDF tab and «Scarica → PDF» show the latest compiled PDF, else the published one. The top bar says «Sola lettura ·
     di <owner>». The publishing switch is only for admins (everyone else sees «Pubblicata» or «Privata»), on the
     course page, in its text and on the home page. An editor reading someone else's course sees no lessons, labs or
     sources (they stay the owner's, decision 117) and no requests for them are made; viewers still see them. Others'
     courses show «di <owner>» in the sidebar, the courses page, the home page and the course page (the API adds
     `owner` to `/api/tree` and `owner`/`can_write` to the home page's courses). Hiding is courtesy, as in decision 124:
     the API refuses all of these anyway. *Alternatives:* greying controls out (says «you can't» on every button for
     nothing); compiling for readers too (the compile service is the editors', and a reader has no use for a build
     newer than the author's last one).
126. **A lesson the user may not change opens read-only, like a share link's read mode (#82).** `/api/lessons` and
     `/api/lessons/{id}` (and its address by number) say `can_write`, computed from the lesson's course like everything
     private (117): the editor follows it, not the role (today only viewers read a lesson they can't change; another
     editor never sees it, an admin changes it). The editor gets one more access mode, `reader`, which is the share
     link's `read` (tools, typing, «non capita», pages, the assistant and «Integra appunti» gone; the notes shown
     rendered) with the app's own links kept: back to the lessons, the subject, the text it went into, and the lab
     when there is one. The title can't be edited, the state is a pill, the bar says «Sola lettura», and the last open
     page is not saved (it is the lesson's, 119). A viewer sees the lesson as it was when opened: following the others'
     saves is `POST /sync`, which is the editors' like every unsafe method, so a reader doesn't poll (reloading brings
     the news). In the lessons list a viewer has no state switch and no delete. «Condividi» is shown only to admins,
     who are the only ones who may make links (115): an editor's own lesson no longer offers it or asks for its links
     on opening (that was a 403). Hiding is courtesy, as in 124. *Alternatives:* deciding from the role (wrong for an
     admin on someone else's lesson, and the next role change would have to remember it); letting viewers sync (a
     reader of the app is not following a lecture live, and a POST open to viewers would be the one exception of
     `require_content`).
127. **A lab the user may not change opens read-only, like a lesson (#83).** The lab JSON (`/api/lessons/{id}/lab`, its
     address by number, and what creating it answers) says `can_write`, from the lesson's course like the lesson (126);
     the share link's lab doesn't (its mode says it). The lab editor gets the same `reader` mode as the lesson: the
     share link's `read` (no upload, rename or delete, no editing a file, no comments to write, change or delete, the
     notes shown rendered, no assistant nor «Chiedi» on lines, no Ctrl+S) with the app's links kept, «Sola lettura» in
     the bar. A lab that doesn't exist yet says so to a reader instead of offering «Crea il laboratorio», and the
     lesson shows «Laboratorio» to a reader only when there is one (126). A reader sends nothing but reads: unsaved work
     a browser kept from an earlier visit is neither restored nor sent, and following others' changes is left out like
     in the lesson (here it would be a GET, but a viewer is not following a class live, and reloading brings the news).
     Only admins ask for the lesson's share links to decide whether to follow them, so an editor's own lab no longer
     gets a 403 on opening. *Alternatives:* letting viewers poll the lab (cheap, but the one page of the app that moves
     by itself for a reader, and the lesson next to it doesn't).
128. **Readers leave comments and suggestions on a block of a published course; its owner accepts, rejects or
     resolves them (#84).** A *draft note* (`draft_notes`, `api/notes.py`) is a comment or a suggestion (the block's
     new LaTeX, with an optional reason) on one block of a chapter, anchored to the block as the reader saw it: its
     text (`src`) and its lines, as `services/blocks` splits the chapter. Creating one needs a course the user can read
     (else 404) that is **published** (else 409: viewers and admins read unpublished courses, but those take no notes)
     and the block still there with that text at those lines (409, like writing in place). The **owner** can't note
     their own course (403: they change the text instead); an admin who isn't the owner can. Notes are seen by their
     author and by whoever may change the course (owner, admins); to anyone else a note is a 404. The author changes
     the text of their note, or deletes it, while it is open (409 once closed); the owner and admins delete any note at
     any time (to clear the list), but don't edit others' words. Closing is for the course's writers (`require_editor`
     on the route, then 403): accept or reject a suggestion, resolve a comment (the wrong kind, or a note already
     closed, is 409; the close is a conditional update, so two at once can't both win). **Accepting** writes the
     proposed LaTeX through the same function as `PUT …/block` (`preview.replace_block`, under the course lock), at the
     block found again: 409 if its text changed since, and the note stays open. **Re-anchoring** happens on every read
     of an open note: the blocks whose text is exactly `src`, the nearest to the stored `start`, give the current
     `start`/`end`; none, and the note says `changed` («testo cambiato») with its old lines. Closed notes keep where
     they were. Unpublishing keeps the notes (the author still sees and edits theirs if they can read the course, which
     an editor no longer can); deleting the course or the chapter deletes them, and so does deleting the author's
     account (like their conversations: an account with notes can be deleted, one with courses can't). The routes
     don't use `access` (which leaves unsafe methods to editors) but `note_access`: any signed-in user, the path's
     course readable and its note visible before the body is read. *Alternatives:* keeping a deleted author's notes
     with no name (`SET NULL`: the owner might still want them, but a nameless note can't be answered, and an account
     is deleted rarely and only without courses); letting the owner note their own text (they have the editor and the
     assistant); notes on unpublished courses for viewers (the product says published content, and an author working
     on a private draft hasn't asked for readers yet); re-anchoring by a fuzzy match (an edited block may mean the note
     no longer applies: the author decides, seeing «testo cambiato»).
129. **A reader picks a block of a published course to comment on it or suggest a change, and sees their notes on the
     blocks (#85).** In the read-only draft of a published course (`can_write` false: a viewer, an editor on someone
     else's course) a click picks one block, as the owner's click does, and the floating toolbar offers «Commenta» and
     «Suggerisci modifica» instead of the assistant's actions (one block at a time: a note is anchored to one). The
     comment is a box for words; the suggestion is the box of the writing in place (113), holding the block's LaTeX,
     plus an optional reason; Ctrl+Enter sends, Esc leaves. The box opens *under* the block, which stays in sight (the
     owner's double click replaces it instead: they are rewriting it, a reader is proposing). A block with the reader's
     notes has a marker in the margin; it opens the notes under the block with their state, and «Modifica» /
     «Elimina» while open. Notes whose block isn't in the draft any more (`changed`, or closed ones whose text was
     replaced) are listed at the end of their chapter, «testo cambiato», with the text they were written on. An
     unpublished course shows the notes but offers nothing to add. An admin who isn't the owner can change the course,
     so they get the owner's draft, not the notes (the API would take their note: they write the change instead).
     *Alternatives:* a side panel of notes (the draft is already between the outline and the assistant, and the note
     belongs next to its words); several blocks per note (the backend anchors one); the suggestion's box replacing the
     block (the reader would lose the text they are proposing to change).
130. **Whoever writes a course finds the readers' open notes on its draft, and accepts, rejects or resolves them there;
     the courses say how many wait (#86).** The owner's draft (and an admin's, who sees everyone's notes) asks for the
     course's notes like a reader's and shows the **open** ones only: a closed note is done for the writer, and stays
     with its state for its author, who looks back on it (129). A block with open notes has the reader's marker, with the
     count; it opens them under the block with who wrote each, the comment or the reason, and a suggestion as a
     **word-by-word diff** of the block's text (`notes.ts` `wordDiff`, struck out what goes, underlined what comes: the
     change is often a word or two in a long paragraph, and side by side would make one read both). «Accetta» writes the
     suggestion (128) and typesets the chapter again, «Rifiuta» closes it, a comment has «Risolvi». Every chapter with
     open notes has a line, «N note aperte» (and how many «su testo cambiato»), that opens the **chapter's list**: every
     open note with the block it was written on; for the writer this list replaces the reader's end-of-chapter one, since
     a note on changed text is one more to deal with. Such a note can be rejected or resolved but not accepted (the
     button says why); a 409 on closing (the text changed under the writer, someone else closed it) says so, and the
     notes and the chapter are fetched again. The notes are fetched again whenever the draft is (after writing in
     place, the assistant, an accepted suggestion), since an open note's place follows the text. The course list
     (`/api/courses`) and the home's courses (`/api/dashboard`) carry `open_notes`, counted in one grouped query for the
     courses the user may change (0 on the others: a reader doesn't count other readers' notes); the home's course card
     and the courses page show it, «N note aperte», as a link to the draft. *Alternatives:* showing closed notes folded
     under the open ones (the history is the author's; the writer would scroll past what is done); a notes panel beside
     the draft (the same reason as 129); a notification when a note arrives (an idea on the board, with replies).
131. **A user who signs in only with passkeys may set a password from Account, without a current one.** The «Password»
     card of Settings → Account is there for everyone: a user with a password changes it (the current one asked), a
     user without one sets it (`POST /api/account/password` with no `current_password`): signing in with a passkey is
     already two factors, so it is proof enough. From then on the user signs in with the password too, may set up 2FA
     and may remove their last passkey; the other sessions are signed out, as on every password change. This replaces
     the «no password for invited users» part of 120 and 124. *Alternative:* asking an admin for a recovery link to get
     a password (a detour for someone already signed in).
132. **An invite link asks for a username and a password, a recovery link for a new password; a passkey is optional,
     made right after.** `POST /api/invite/{token}/accept` takes `username` (not for a recovery link) and `password`
     (12 characters at least, like everywhere): accepting consumes the link as before (one transaction, conditional
     `UPDATE`, a taken username rolls back and leaves the link usable) and creates the user with that password, or, on a
     recovery link, replaces the user's password, signs out all their sessions and keeps their passkeys. The passkey
     ceremony is gone from the invite routes: the page offers «Crea anche una passkey» and, once signed in, makes it
     through the user's own `/api/account/passkeys` routes; a cancelled prompt leaves the account made, says so and
     points to Account. This replaces the passkey-only accounts of 120, 121 and 123: a password works on every device
     and browser (a passkey needs a recent one, and HTTPS), and someone who lost their passkey or forgot their password
     gets back in the same way. Users invited before keep their passkeys and set a password from Account (131).
     *Alternatives:* password or passkey, one of the two (two kinds of account, and recovery would depend on which);
     the passkey ceremony inside the accept transaction (the invite routes would keep a second copy of registration for
     an optional step).

## A simpler app

133. **No concept map.** The «Mappa» page (`/admin/map`), `GET /api/concepts`, `services/concepts.py` and the «N concetti
     in comune» line of the home's cards are gone (this removes 54). On real courses half of its links joined unrelated
     sections (an operating-systems section on measuring performance with a deep-learning one on data augmentation):
     keeping each section's mutual best match between every two courses always yields a "least bad" pair, and the
     embedding model (short-paraphrase MiniLM, sections averaged) scores those pairs as high as the true ones, so no
     threshold separates them. With a handful of courses it only said what their author already knows. The embeddings
     stay for search and the assistant's retrieval. *Alternatives:* a stricter centred threshold (tuned on a few pairs,
     wrong again with the next course); a larger embedding model (the forced best match stays); candidate pairs
     confirmed by the AI provider and shown beside a section while reading (worth it only if the need shows up).
134. **The home page is the list of subjects.** `/admin` shows what the courses page showed (grid or list, the filter,
     «Nuova materia»), and `/admin/courses` redirects there with its query, so `?new=1` and old bookmarks keep working.
     Each card says which subject, whether it is fine (the state pill; «In lavorazione» while an import, a compile or the
     assistant runs, followed every 4 seconds; a failed compile adds «Correggi», which opens the text at the broken
     chapter with the assistant asked to fix it) and whether it is published (the switch for admins, the flag for the
     others), plus the readers' open notes. The activity list with its filters, the assistant's latest turns and the
     stat tiles are gone from it: the jobs are in Attività (user menu), the turns in the assistant's panel, and the
     latest AI review is a line on the course page (`GET /api/courses/{id}/review/latest`), only for whoever may change
     the course. `/api/dashboard` returns only `courses` (no `activity`, `ai_activity`, `recent_documents`,
     `recent_courses`, `jobs` or per-course `review`). *Why:* the home showed four lists at once, and the one to act on
     (the subjects) shared the screen with three that repeated other pages. *Alternatives:* keeping the home and
     trimming it to the cards (two pages with the same list); keeping a short error list above the cards (the card
     already says it).
135. **No list of all the lessons.** `/admin/lessons` redirects to the course in `?course=`, or to the home page: a
     lesson is always looked for through its subject, and the course page already lists its lessons, now with the
     delete button the list had. «Nuova lezione» is one dialog (`lessons/NewLesson.tsx`) opened in place from the home
     page («Prendi appunti a lezione», the subject to choose), the course page and the text (the rail, the empty
     course, the «…» menu), with the subject already chosen; it lists only the subjects the user may change. The
     lesson's back arrow leads to its course; the installed app opens on the home page. The sidebar keeps «Materie» and
     the subjects, and the phone's bottom bar (Materie, Lezioni, Mappa) is gone: the title leads home and the user
     menu has «Materie». *Why:* a list of every lesson of every subject was never where a lesson was looked for, and it
     was the page the installed app opened on. *Alternatives:* keeping the list filtered on one subject (the course page
     is that list); a bottom bar with a single tab.
136. **A subject's card leads back into its lesson.** `/api/courses` gives each course its `last_lesson` (`number`,
     `title`, `status`): the lesson most recently written in (`lessons.updated_at`, moved by every page saved), only on
     the courses whose lessons the user may see (their own; everything for admins and viewers), `null` otherwise. The
     card on the home page (and its row, in the list view) shows it as «Continua: <title>», or «Ultima lezione:
     <title>» once completed or for whoever only reads it, one click from the lesson. *Why:* going back to the lesson
     in progress was the one use of the list of all lessons (135). *Alternative:* the lesson the user last opened (one more thing to store per user, and the
     one written in is almost always the same).
137. **«Non capita» marks and the last open page are each user's (#87).** `lesson_marks` (page, user) holds a mark,
     `lesson_places` (lesson, user → page) the page a user had open last; both go with the page, the lesson or the user.
     The lesson and its sync give each user only their own marks and place, an undo brings a page back with the mark of
     whoever undoes it, and share links still see none. The marks and places there were went to the course's owner.
     Who may set them is unchanged (whoever may change the lesson). *Why:* with several users on one lesson (its owner
     and an admin), one user's mark or reading position showed up for the other. *Alternative:* keeping them on the
     page and the lesson, seen by everybody (a mark is a note to oneself, not part of the notes).
138. **Deleting a user hands their courses to someone else first (#90).** `DELETE /api/users/{id}?courses_to=<user>`
     moves every course the user owns to `courses_to`, then deletes the user, in one transaction: the courses keep
     their text, lessons, labs, jobs and publication, and only the owner changes. The heir must be another user, an
     author or an admin, and not disabled (422 otherwise), since only they may change a course; without `courses_to`
     a user who owns courses is still a 409. In «Utenti» the delete button works for everybody but oneself: for a user
     with courses the dialog asks whom they go to (the admin who deletes, by default) and confirms with «Passa le
     materie ed elimina». What was the user's own goes with them as before: passkeys, sessions, conversations with the
     assistant (even on the courses handed over: a conversation is its author's, 119), draft notes, «non capita» marks
     and last open pages. *Why:* a user who left could only be disabled, and their courses stayed with nobody to look
     after them. *Alternatives:* a separate «transfer» action (two steps where one is wanted, and a user without
     courses is only a step away from being deleted anyway); deleting the courses with the user (the material is
     the point of Lecta).
139. **A course is a plain LaTeX project: the stored text uses no macro of Lecta's.** The text was full of commands
     defined only in Lecta's preamble, so a downloaded project needed that preamble, and an offline editor or another
     template showed errors or nothing. Now only standard commands and CTAN packages reach a course. Pictures: the
     import's models still write the three shorthands (`\lectaimage`, `\lectaimagewithtext`, `\lectaimagepair`, short
     and easy to check, with picture ids), but `latexmacros.expand_images` writes them out as `figure` + `minipage` +
     `\includegraphics` with adjustbox's `max width`/`max height` (the same sizes the macros had) before the compile
     check, so what is checked and stored is plain LaTeX. The assistant writes the same figures itself (its prompt
     gives the three forms), and the import keeps `\includegraphics{images/…}`, the pictures of the previous version of
     a lesson that it copies when generating the lesson again. A missing picture is now a compile error instead of
     a box saying so. Review notes (a doubt, a picture the notes cite but nobody uploaded) are todonotes'
     `\todo[inline]{…}` instead of `\review{…}`; a published build (and the public source download) hides them by
     passing `disable` to the package with `\PassOptionsToPackage`, a kernel command, before the preamble. The default
     preamble writes the theorem names in the course's language (`templates.default_preamble`, it/en/fr/de/es/pt)
     instead of choosing them with `\lectaname`/`\lectalang` at compile time; the build-time tail loads graphicx,
     adjustbox, float and todonotes when a course's own preamble lacks them. `\lectafigure` (which no course used)
     and the compile service's precompiled standalone figures (`figures-cache/`, `/figure`) are gone: a drawing is
     TikZ code in `figures/NAME.tex` pulled into a `figure` with `\input` (inside `\adjustbox{max width=\linewidth}`),
     so it compiles in any editor; the draft's cache key follows the files a block `\input`s, and editing a figure
     compiles the chapters that `\input` it. An error in a drawing now stops the chapter, as in any LaTeX project.
     `main.tex` carries no hook either: the build's root file issues `\includeonly` itself (a kernel command that
     works before `\documentclass`), and a new course's `main.tex` no longer defines `\lectalang`. pandoc's
     `\tightlist` (a macro of pandoc's own template) is removed from the converted Markdown notes.
     Migration `0034` carries the existing courses over, like `0017`: every text file is rewritten into a new blob
     (picture commands written out at the sizes the course's own definitions had, `\review` → `\todo[inline]`,
     the `main.tex` hooks dropped), the undo snapshots and the chapter index follow the new hashes, draft notes are
     rewritten, and a preamble loses the macro definitions (theorem names written in the course's language); one that
     was a copy of the old default is dropped, so the course follows the new default. Nothing in the preamble or the
     build defines a Lecta macro any more. *Alternatives:* keeping the macros and shipping their definitions with every download (still
     useless in another template, and any change to them changes old text); `wrapfig`/`subcaption` (closer to what an
     author would write, but wrapfig floats badly next to lists and theorem boxes).
140. **Nothing typeset may run past the margin.** In LaTeX a line overflows when it holds something that cannot break:
     `\underline{…}`, `\colorbox`, `\mbox` and `\fbox` box their whole argument, as do a long formula, an `l`
     column of a table or a long `\texttt` identifier; the PDF then prints into the margin and the draft, which crops
     each block to its ink, drew a picture wider than the page. The default preamble loads `soul`, whose `\ul{…}` and
     `\hl{…}` underline and highlight word by word and break like normal text (the build-time tail loads it for courses
     with their own preamble), and sets `\emergencystretch` so a paragraph stretches its spaces before overflowing.
     Every prompt that writes LaTeX (`FIT_RULE`) says to use them and to split formulas, size table columns and keep
     identifiers in `\url` or verbatim. *Alternatives:* `ulem`'s `\uline` (no highlight); redefining `\underline`
     (a macro of our own again, and wrong in maths); `lua-ul` (LuaLaTeX only).
     What still overflows is caught where it shows. The draft gives a block `overflow_mm` when its ink passes the
     text width by more than 3 bp (about 1 mm: frame strokes and italics stay under 2), and `DocView` scales such a
     block as a whole so that it spans exactly the page: the draft never runs off the page, on a phone either
     (`e2e/tests/11-draft-margins.spec.ts`). Whoever may change the course sees «Esce dal margine di X mm» under it;
     readers only see it fit. *Alternatives:* cropping the picture to the text width (hides text); a horizontal
     scrollbar per block (the reader has to notice it, and it still looks broken).
     The writers must fix it. When the assistant would end an answer, the chapters it changed are typeset in the draft
     and the blocks on changed lines with `overflow_mm` go back to it as a note (`agent.margin_check`, at most twice
     per turn, a «Controllo dei margini» step for the user); what was already too wide elsewhere is not its doing and
     is left alone. `check_build` lists the lines more than 3 pt too wide (`texlog.overfull`) and is not ok while
     there are any. The import's compile check treats them as errors for its automatic fix (the text is still written
     if they stay, with a warning in the job's log). A block written by hand is saved as written and only marked.
141. **A signed-in user's `/` is their dashboard.** The middleware redirects `/` to `/admin` when someone is signed in
     (as `/login` already did); anonymous visitors still get the public landing page. The public site stays reachable
     for them as `/?public`, which «Vista pubblica» in the admin top bar and user menu opens and which the public pages'
     back links (brand, «Materie» in the reader, the 404 page) use while signed in (`publicHome` in `lib/links.ts`).
     *Alternatives:* redirecting without an escape hatch (a signed-in user could never preview what visitors see, and
     «Materie» in the reader would bounce them to the dashboard); deciding from the `Referer` (not sent everywhere).
142. **Lecta is cut down to lessons and labs; the readers' notes go first.** The study text did not work as hoped, so
     everything about it is removed, one feature per commit, leaving the lessons (slides, notes, ink, the slide
     assistant) and their labs. The first to go are the readers' notes on a published course (128–130): `api/notes.py`,
     `draft_notes` (dropped by migration 0035; its downgrade makes the empty table again), `workspace/DraftNotes.tsx` and
     the open-notes counts of the course lists. *Alternatives:* keeping the study text and only removing «Integra
     appunti» (the text would have no way in but the assistant, and its whole stack would stay to maintain).
143. **«Integra appunti» goes: a lesson's notes no longer become the study text.** The import (DECISIONS 57–65, 88,
     139–140) is removed whole: `api/uploads.py` and `/api/lessons/{id}/generate`, the pipeline that extracted, read,
     wrote and placed the material (`pipeline/ingest`, `read`, `compose`, `apply`, `placement`, `analyze`,
     `pdfextract`, `lesson`, `common`, `requests`), the source files with their viewer and the course assistant's
     source tools (`list_sources`, `read_source`, `view_source_page`, `extract_source_image`), the vision,
     handwriting, writing and classification roles with their prompts and settings, the lab's comments carried into
     the text, and `generated_at` / `last_result` on the lessons. Migration 0036 drops `uploads`, `source_files`,
     `source_links`, `ingest_items` and `ingest_figures`, the two lesson columns, the edited versions of the import's
     prompts and the settings of its roles and steps; the downgrade makes the empty tables and columns again. The files
     the imports left in the blob store and under `data/uploads/<n>` are not touched by it. `lessons.chapter_id` and
     the markers around a lesson's section stay for the lessons already written into a chapter, until the study text
     itself goes. *Alternatives:* keeping the pipeline unused (a large, untested surface); keeping the source files as
     a reference library (nothing would add to it any more).
144. **No retrieval index.** Its users are gone: placement (143) and the map (133); the course assistant only used it
     for `find_related`, which `grep` and `course_overview` cover for one course. Removed: `pipeline/indexer.py` and
     its loop in the worker, `services/embeddings.py`, `semantic.py`, `retrieval.py`, the `embeddings` settings and
     their page, `/api/settings/embeddings/benchmark`, `/api/index/status` and `/api/index/rebuild`, the `index.rebuild`
     and `embeddings.benchmark` jobs, and from the image the embedding model, `fastembed` (with onnxruntime, numpy,
     tokenizers, huggingface-hub) and pandoc (only the import used it). Migration 0037 drops `index_chunks` and
     `index_state` (derived data: nothing is lost) and the jobs of those kinds; the downgrade makes the empty tables
     again. The `pgvector` package stays because migration 0005 imports it, and the database image keeps the extension.
     The worker no longer keeps ~700 MB of model in memory. Full-text search over the files (`project_files.tsv`) is a
     different thing and stays. *Alternatives:* keeping lexical retrieval only (the assistant's `grep` does the same
     job within a course).
145. **No public site: courses are never published.** With the study text on its way out (142) there is nothing left
     worth a public reader, and the lessons already have their own share links. Removed: the publishing switch and
     `/api/courses/{id}/publish`, the publish job and the automatic rebuild of a published course
     (`LECTA_REPUBLISH_QUIET_S`, `pipeline/publish.py`), the public API but `/api/public/site` (its name only) and the
     shared lessons' `/api/public/lesson/…`, the public pages (home, `/courses/<slug>`, `/search`) and their reader, the
     «Vista pubblica» link, and the description, byline and indexing switch of the site settings. Editors now read only
     their own courses (`readable` / `can_read` lose the published case and the `private` flag), so lessons and labs
     follow the same rule as the rest. `/` sends a signed-in user to `/admin` and everyone else to `/login`; robots.txt
     disallows everything. Migration 0038 drops `publications` and `courses.published`, `current_publication_id` and
     `publish_requested_at`, deletes the finished publish jobs and builds (cancelling active ones) and strips the
     removed site settings; the downgrade makes the empty table and the columns again (every course unpublished). The
     PDFs of past publications stay in the blob store. *Alternatives:* keeping a read-only public listing of PDFs
     (the PDF itself goes with the study text).
146. **No study text: a course is its lessons and labs.** The last piece of 142. Removed: the course assistant
     (`pipeline/agent.py`, `agent_tools.py`, the prompts `agent.system` and `agent.review`, the review card and the
     margin check), the chapters and the LaTeX project behind them (`services/projects.py`, `blocks.py`, `draft.py`,
     `latex.py`, `latexmacros.py`, `tables.py`, `templates.py`, `texlog.py`, `compile.py`, `source_export.py`), the
     text's page (`/admin/courses/{id}/testo`, the outline, the draft, the PDF tab, the block editor) and its API
     (`api/editor.py`, `api/preview.py`, the chapter, draft, compile, PDF, source and template routes), the LaTeX and
     template settings, «Esporta tutto», the `latex` compile service with its volumes and `LECTA_LATEX_*` settings, and
     the course's chapters field, engine, preamble and guidelines. The lessons' and labs' assistants lose
     `read_chapter`; a conversation must now name a lesson or a lab (422 otherwise). Search keeps working on what is
     left: course names, lesson titles and the notes on the lessons' pages (`ILIKE`, a snippet around the match).
     Migration 0039 drops `chapters`, `project_files` and `builds`, `lessons.chapter_id`, `chat_sessions.chapter_id`,
     `chat_messages.review`, the three course columns, the course conversations with their messages, the two prompts'
     edited versions and the `latex` and `template` settings (counted in the log); the downgrade makes the empty tables
     and columns again. The files under the old `latex-work` volume and the blobs of past builds are not touched.
     *Alternatives:* keeping the chapters as plain markdown pages (another editor to build and keep, for a part of the
     app that is being dropped); keeping the PDF export of the lessons' notes per course (the lessons already export
     their own PDF).
147. **No job queue.** After 143–146 the only job left was the diagnostic `demo.sleep`: the import, the index,
     publishing and compiling, which were the queue's reason to exist, are gone, and the assistants' turns run in the
     backend. Removed: the `worker` service and `app/worker/` (runner, context, registry), `services/jobs.py`,
     `api/jobs.py` (list, detail, logs, problems, events, cancel, retry, delete), `/api/diag/jobs/demo`,
     `/api/dashboard/counts` and the sidebar's polling of it, the Attività page and its job pages, the job breakdown of
     the costs and the jobs in a course's state, which is now only «In corso» (a lesson not yet «Completata») or
     «Completata». The worker's one start-up task (removing the old `data/audit` copies) runs in the backend's start-up.
     Migration 0040 drops `jobs`, `job_logs` and `job_steps` (counted in the log); `audit_log.job_id` stays for the
     calls already logged. The downgrade makes the empty tables again. *Alternatives:* keeping the queue for future
     background work (a service, a polling loop and four tables for nothing today; it can come back with its use).
148. **A course's dispensa comes from its repository's latest release, compiled by Forgejo Actions, and Lecta proxies
     it.** The dispensa is LaTeX in `dispensa/` of the course's repository; Lecta shows its PDF on the course page and
     in a read-only viewer (docs/REPOSITORY.md, «La dispensa»). The PDF is the latest release's first `.pdf`, else the
     first PDF in `dispensa/` (repositories without the workflow yet). A release, not a committed PDF: every compile
     committed to `dispensa/` adds a blob to the LFS history, while a release file has a stable id to cache and a tag
     to show, and drafts or pre-releases can try a build without showing it. Lecta downloads it with its own token
     (the repositories are private and readers may have no Forgejo account) and keeps one copy per course in
     `DATA_DIR/dispensa/`, named after the version: no table, no migration, the old copy goes when a new one comes;
     `?v=<id>` serves that copy without asking Forgejo, since pdf.js reads a PDF in several range requests. The
     release is named after the commit that made it and its notes say «N pagine», which Lecta reads: the card shows
     the date once, not in the title too. The release file is fetched from `/attachments/{uuid}` (the API's asset
     route only describes it). The runner that compiles it has a Docker of its own (dind) on a network with Forgejo
     only, without internet, its API on a unix socket the jobs can't reach: classmates who can push can push a
     workflow. *Alternatives:* reading `dispensa/main.pdf` from the branch (keeps the LFS growth, no version to
     show); Lecta compiling the LaTeX itself (the compile service was removed with the study text, DECISIONS 146);
     linking to Forgejo instead of proxying (readers without an account couldn't open it); the runner on the host's
     Docker socket (a workflow could reach the host).
