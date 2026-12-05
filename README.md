# Lecta

Self-hosted platform for university notes, worked on with an AI assistant.

* **Lessons**: take notes during the lecture, Markdown next to every slide and pen strokes over it, on a tablet or a
  laptop; stuck on a slide, its ✦ button asks the assistant about it in a popup (it sees the slides around it and reads the whole
  lesson); a lesson's **lab** holds the files explained in class, to read and comment.
* **Courses**: a course gathers its lessons and their labs; search finds a course, a lesson or a word in the notes.
* **People**: no sign-ups. An admin invites others with a link and they sign in with a password or a passkey, as readers (everything,
  read-only) or authors (their own courses). Nothing is public: `/` leads to the sign-in.

Everything in Docker, every setting in the web UI.

## Quick start

```sh
docker network create webnet   # only if it doesn't exist yet
docker compose up -d --build
docker compose logs backend | grep "setup code"
```

Point your HTTPS reverse proxy at `http://lecta-frontend:4321` on `webnet`, open the site and follow the setup wizard.
Details: [docs/DEPLOY.md](docs/DEPLOY.md).

## Documentation

| | |
|-|-|
| [DEPLOY.md](docs/DEPLOY.md) | running, first setup, AI providers, configuration, backup and restore, recovery |
| [DEVELOPMENT.md](docs/DEVELOPMENT.md) | tests, repository layout, the planning board |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | services and networks, security boundaries |
| [WORKSPACE.md](docs/WORKSPACE.md) | courses and search |
| [LESSONS.md](docs/LESSONS.md) · [LABS.md](docs/LABS.md) | lessons and their labs |
| [REPOSITORY.md](docs/REPOSITORY.md) | the courses on Forgejo: sending lessons, importing new ones, the dispensa from releases |
| [AI-WORKSPACE.md](docs/AI-WORKSPACE.md) | API contract of the lessons' and labs' assistant |
| [STATUS.md](docs/STATUS.md) · [DECISIONS.md](docs/DECISIONS.md) · [PLAN.md](docs/PLAN.md) | where things stand, choices made, the original plan |

Open work, ideas and bugs: the [Features board](https://github.com/users/enricocovili/projects/1).
