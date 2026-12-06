# Repository: the courses on Forgejo

A course can have a git repository on a [Forgejo](https://forgejo.org) server, so the notes and the slides of its
lessons can be shared with people who don't use Lecta (classmates who clone the repository, read it on the web or add
lessons of their own). Lecta is the place where the notes are written; the repository gets them when asked.

## The connection (Settings → Repository Git, admins)

| field | what it is |
|-|-|
| Indirizzo per Lecta | how the backend reaches Forgejo: on the same host, a shared Docker network (`http://forgejo:3000`) |
| Indirizzo pubblico | what people open (`https://git.example.com`): the links Lecta shows |
| Proprietario | an organisation the new repositories go under; empty: the account of the token |
| Token | an access token of the account Lecta writes as (a bot user is best), with read and write on repositories and user |
| Indirizzo di Lecta per Forgejo | where Forgejo reaches Lecta for the webhook (`http://lecta-frontend:4321` on a shared network); empty: no webhook |

The token is stored encrypted (`appsecrets`, like the providers' keys) in the `forgejo` settings row, which is not one
of the generic settings sections: `/api/forgejo` never sends it back, only `has_token`. Saving without a token keeps the
stored one; an empty token removes it. «Prova la connessione» signs in with it and shows the account and Forgejo's
version. These calls are not AI calls and don't go through the egress gate (`services/forgejo.py`).

## A course's repository (course settings → Repository Git)

One repository per course, private. Whoever may change the course (its owner, the admins) can:

* **create** one (`POST /api/courses/{id}/repo`, the name defaults to the course's slug) under the configured
  organisation, or under the token's account;
* **link** an existing one (`PUT`, `owner/name`): Lecta's account must be a collaborator with write access;
* **unlink** it (`DELETE`): Lecta forgets it, the repository stays on Forgejo.

Everyone who reads the course sees which repository it is (`GET`, with the public link). Who may read the repository
is decided on Forgejo: add the classmates there as collaborators.

PDFs are kept in **Git LFS**. Forgejo's files API writes a file as an LFS pointer only when the `.gitattributes` already
in the branch says so, so the first commit of a new repository is `.gitattributes` alone
(`*.pdf filter=lfs diff=lfs merge=lfs -text`), then the README; linking an existing repository adds the rule (one commit)
when it is missing. Commits carry the Lecta user as author (`lecta@noreply.invalid`); the committer is the token's account.

## «Invia al repo» (a lesson's top bar, owners)

The button sends the lesson to `lezioni/NN-titolo/` in its course's repository (the folder is chosen the first time and
kept: renaming the lesson doesn't move it), in **one commit** authored by the user:

* `appunti.md`: the typed notes, under a heading per slide (the «Appunti (.md)» download);
* `slide.pdf`: **the slides as uploaded when nothing is written on any page**, else the annotated PDF (slides and added
  pages in order, with strokes and typed text: the «PDF con le tue scritte» download). A lesson with no slides and
  nothing written has no PDF.

**Only what changed is sent.** `lesson_repo` keeps, per file, its path, the hash of what it was made from (`source`:
the notes' text; the slides' blob, or the slides with every page's order and strokes) and the git blob it got. Pressing
the button compares the sources first, so the annotated PDF is drawn only when the ink changed, and nothing at all is
committed when nothing changed. The editor saves what is still unsaved before sending; the button shows a dot when
something is waiting to be sent (`GET /api/lessons/{id}/repo` → `pending`).

**Changes made in the repository.** Before writing, Lecta lists the lesson's folder on Forgejo:

* a file Lecta is about to write that was changed (or deleted) there since Lecta's last commit, or that exists without
  Lecta having written it, is a **conflict**: nothing is committed and a dialog lists the files; «Invia comunque»
  sends again with `force` (the other version stays in the repository's history);
* a file changed there that Lecta has no new version of is left as it is (`kept`): changes made in the repository are
  never imported into the lesson's notes.

A lesson moved to a course with another repository starts afresh in that one.

## Lessons added in the repository

A classmate adds a lesson by pushing a folder under `lezioni/` with the slides' PDF in it. Lecta makes a lesson of
every folder it doesn't know (one it neither sent nor imported for this course and repository): its slides are the
folder's PDF (the first by name; the folder's other files are ignored), its title the folder's name without the
leading number («07-trasformata-di-fourier» → «Trasformata di fourier»). A folder without a PDF, with a PDF that isn't
one or that is over the upload limit is skipped, and listed. **Lessons Lecta already has never change**: their notes
are written in Lecta only.

* **«Importa dal repo»** on the course page (whoever may change the course; `POST /api/courses/{id}/repo/import`).
* **The webhook**: with «Indirizzo di Lecta per Forgejo» set, creating or linking a repository (and the button) adds
  a push webhook to it, signed with a secret made when the connection is first saved. `POST /api/public/forgejo/hook`
  is public but answers 404 to anything not signed with it (HMAC-SHA256 of the body, `X-Forgejo-Signature`); a valid
  push makes every course linked to that repository import, after the answer. Pushes whose commits are all Lecta's
  own (author `lecta@noreply.invalid`) are ignored, and an import and a push of the same course never run at the same
  time (one lock per course: the backend is one process), so a lesson Lecta just sent isn't imported back.

An imported lesson remembers that its PDF is the repository's file: «Invia al repo» writes `appunti.md` next to it,
leaves the PDF alone while nothing is written on the slides, and replaces it with the annotated one (same path) once
something is. A classmate's `appunti.md` already in the folder is a conflict the first time, as above.

On Forgejo, the webhook needs Lecta's host in `[webhook] ALLOWED_HOST_LIST` (Forgejo refuses private addresses by
default), e.g. `FORGEJO__webhook__ALLOWED_HOST_LIST: lecta-frontend`.

## La dispensa

A course's dispensa is the PDF compiled from the LaTeX in `dispensa/` of its repository. The course page shows it
above the lessons, to whoever reads the course: its title (the release's name), date, pages and size, the release's tag
or the commit in a tooltip, with «Apri», «Scarica» and the link to Forgejo; nothing when the course has no repository or the repository no PDF. «Apri» reads it in Lecta
(`/admin/courses/{id}/dispensa`): its pages drawn by pdf.js like a lesson's slides, read-only, with the lesson's search
(Ctrl+F) over their text, a page number to jump to, zoom, and back at the page last read on that device (kept in the
browser; a zoom or a turned phone keeps the page being read).

Lecta shows the dispensa it finds now, asking Forgejo each time (`GET /api/courses/{id}/dispensa`, for whoever reads the
course; `null` without one):

1. the first `.pdf` file, by name, of the repository's **latest release** (Forgejo's `releases/latest`: drafts and
   pre-releases don't count, so a pre-release is a way to try a build without showing it);
2. else, while there is no release with a PDF, the first PDF in `dispensa/` on the default branch.

The answer says where it came from (`source`: release | branch), the version (the tag, or the short commit that last
changed the file), its title (the release's name, or the file's path), date, size, page count (`pages`: read from the
release notes' «N pagine», which the workflow writes; null otherwise), file name, the link to it on Forgejo, and an `id`
naming that version.

`GET /api/courses/{id}/dispensa.pdf` serves the PDF (`?download=1` as an attachment). Readers may have no Forgejo
account, so Lecta downloads it with its token and **keeps one copy per course**, under `DATA_DIR/dispensa/`, named after
the version: a new version is downloaded once, the next time it is asked for, and replaces it. With `?v=<id>` the copy
Lecta has is served without asking Forgejo (pdf.js reads a PDF in several range requests); a `v` whose copy is gone
gets the current one. A release's file is fetched from the web side (`/attachments/{uuid}` with the token: the API's
`releases/{id}/assets/{id}` only describes it); a file on the branch through `media/`, which resolves LFS.

### Compiling it on Forgejo Actions

[`dispensa-workflow.yml`](dispensa-workflow.yml), committed to a course's repository as `.forgejo/workflows/dispensa.yml`
(and Actions turned on for that repository: its settings → Units, or `has_actions: true`), compiles `dispensa/main.tex`
with `latexmk -pdf` on every push to `main` that changes `dispensa/` (or by hand), then publishes a release
`dispensa-YYYYMMDD-HHMMSS` named after the commit's subject (what changed: Lecta shows the date apart), with the PDF
attached as `<repository>.pdf` and «Commit abc1234, N pagine.» as its notes, and deletes the releases of the dispensa beyond the last 10. It runs on a runner with the label `tex`: an image
with TeX Live, git, curl and python3. The runner has no internet, so the workflow uses no `uses:` actions: it clones
through `$FORGEJO_INTERNAL_URL` (set by the runner) with the job's token, which may also create releases.

## Deploying it next to Forgejo

The backend has no internet on `internal` and reaches only AI providers on `egress`, so it gets a third network shared
with Forgejo, internal too:

```yaml
# Forgejo's compose: networks: [webnet, git]  …  git: {name: forgejo-git, internal: true}
#   and FORGEJO__webhook__ALLOWED_HOST_LIST: lecta-frontend
# Lecta's compose:
  backend:
    networks: [internal, egress, forgejo-git]
networks:
  forgejo-git:
    external: true
```

Forgejo sends the webhook to `lecta-frontend` over `webnet` (both are on it for the reverse proxy). On Forgejo, make a
bot user for Lecta (e.g. `lecta`), an organisation for the courses' repositories with the bot in its Owners team, and a
token of the bot with the scopes `write:repository`, `write:organization` and `read:user`; then fill Settings →
Repository Git (`http://forgejo:3000`, the public address, the organisation, the token, `http://lecta-frontend:4321`).
Classmates get Forgejo accounts and are added to the repositories (or to a team of the organisation) as collaborators.

**The runner.** Forgejo needs `FORGEJO__actions__ENABLED: "true"`. The runner (`code.forgejo.org/forgejo/runner`)
gets a Docker daemon of its own (a `docker:dind` sidecar) so jobs never touch the host's Docker, and a third internal
network (`forgejo-actions`) with Forgejo and nothing else: classmates who can push to a repository can push a workflow.
The dind daemon listens only on a unix socket shared with the runner, never on TCP: the jobs run in its network
namespace (`container.network: host`, so they resolve `forgejo`) and must not reach its API. dind can't pull without
internet: the TeX image is built on the host and copied into it (`docker save … | docker exec -i <dind> docker load`),
by a script run nightly and after each rebuild that copies only an image whose content differs (compare the layers
and run settings: the IDs differ between the host's store and dind's containerd store even for the same image). Register the runner for the
courses' organisation only (`forgejo forgejo-cli actions register --scope appunti --labels tex …`), and in its
`config.yml` set `labels: ["tex:docker://<the image>"]`, `envs: {FORGEJO_INTERNAL_URL: http://forgejo:3000}`,
`cache.enabled: false`, `container.docker_host: "-"`.
