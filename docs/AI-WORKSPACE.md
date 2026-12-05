# The assistant: API contract

Lecta's assistant lives in two places: on the slides of a lesson ([LESSONS.md](LESSONS.md#asking-about-a-slide)) and
in a lesson's laboratory ([LABS.md](LABS.md#the-assistant)). Both use the chat API below; the course itself has no
assistant any more (DECISIONS 146). Every call is under `/api`, with the cookie and CSRF like the rest.

## Conversations

A conversation belongs to one lesson (`lesson_id`) or to the lab of one lesson (`lab_id`), never to both and never to
the course alone (422).

* `GET  /api/chat/sessions?course_id=&lesson_id=` (or `&lab_id=`) → the list.
* `POST /api/chat/sessions` `{course_id, lesson_id | lab_id, title?}` → the session (404 when the lesson or lab is not
  the course's).
* `GET  /api/chat/sessions/{sid}` → `{id, course_id, title, messages: [Message]}`.
* `DELETE /api/chat/sessions/{sid}` (409 while a reply is running).

## A turn

`POST /api/chat/sessions/{sid}/messages` starts a turn in the background and returns at once:

```json
{
  "content": "Spiegami meglio questo passaggio",
  "scope": {"page_id": 12, "region": [0.1, 0.2, 0.6, 0.5], "mode": "ask"}
}
```

* `scope.mode`: `"ask"` (default), `"edit"` or `"explain"`. On a lesson both `ask` and `explain` only explain, `edit` is
  422. In a lab `explain` never changes the files.
* A lesson's scope: `page_id`, optionally `region` (the area of the page asked about, x0, y0, x1, y1 in page widths; 422
  when it is not inside the page or comes without `page_id`; a page of another lesson is 404). A lab's scope: `file_id`
  and an optional `selection` of lines.
* → `{"message": Message (user), "reply": Message (assistant, status "streaming")}`; 409 `{detail}` when no model is
  set for the “chat” role (Settings → Models), or when another turn is running on the same lesson or lab.

Stream the reply (Server-Sent Events; replays from the start, or after `?after=<seq>`; reconnecting is safe):

`GET /api/chat/replies/{reply_id}/events`

| event | data |
|-------|------|
| `text` | `{"delta": "…"}` assistant text (markdown) |
| `tool` | `{"id": "t1", "name": "read_file", "label": "Legge main.py", "status": "running"}` |
| `tool_done` | `{"id": "t1", "ok": true, "summary": "212 righe"}` |
| `change` | `{"files": [ChangedFile]}` cumulative, after each write (labs only) |
| `done` | `{"reply": Message}` final |
| `error` | `{"message": "…"}` final |

Other calls:

* `POST /api/chat/replies/{reply_id}/cancel` stops the turn (edits already made stay; the turn can still be undone).
* `POST /api/chat/replies/{reply_id}/undo` restores what a lab's turn changed → `{"ok": true, "restored": [paths],
  "skipped": [paths changed since]}`; 409 while the reply runs or when it changed nothing (always, on a lesson).

`Message`:

```json
{
  "id": 41, "role": "assistant", "status": "streaming|done|error|cancelled",
  "content": "markdown text (the suggestions block removed)",
  "scope": {}, "steps": [{"id": "t1", "name": "edit_file", "label": "Modifica main.py", "status": "ok|error|running", "summary": "…"}],
  "change": null, "suggestions": ["Aggiungi un esempio numerico", "…"], "reply_to": 40,
  "error": null, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "created_at": "…"
}
```

* `change` (when a lab's turn wrote something): `{"status": "applied|undone", "files": [ChangedFile]}`.
* `ChangedFile`: `{"path": "main.py", "op": "modify|create|delete|rename", "added": 12, "removed": 3, "hunks":
  [{"from_line": 40, "to_line": 52}]}`; `hunks` are line ranges in the **new** text.
* `suggestions`: short follow-up prompts shown as chips under the reply.

## Where the turn runs

`pipeline/turns.py` drives a turn: the model rounds, the tool calls, the events and the cost, up to `agent_max_steps`
rounds (Settings → AI e costi). A bench prepares it: `pipeline/lesson_agent.py` (the whole lesson in the system prompt,
the pictures of the pages around `page_id` in the question, no earlier turns, tools in `lesson_tools.py`) or
`pipeline/lab_agent.py` (prompt `lab.system`, tools in `lab_tools.py`, its own snapshot and undo by file versions).
Turns run in the background: closing the tab doesn't stop them, and reopening reattaches to the stream.
