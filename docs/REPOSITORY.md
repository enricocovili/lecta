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
