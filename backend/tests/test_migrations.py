"""Schema migrations that drop a feature: they go forward and back on a scratch database."""

from __future__ import annotations

import asyncpg
import pytest
from alembic import command
from alembic.config import Config as AlembicConfig

from .test_rename_migrations import ALEMBIC_INI, run, scratch_db  # noqa: F401  (fixture)


def test_the_inbox_table_goes_and_comes_back(scratch_db):  # noqa: F811
    dsn, upgrade_to = scratch_db
    tables = "SELECT count(*) AS n FROM information_schema.tables WHERE table_name = 'inbox_items'"
    upgrade_to("0018")
    run(dsn, "INSERT INTO inbox_items (status, title, bundle) VALUES ('open', 'vecchio', '{}'::jsonb)")
    upgrade_to("0019")
    assert run(dsn, tables)[0]["n"] == 0
    command.downgrade(AlembicConfig(ALEMBIC_INI), "0018")
    assert run(dsn, tables)[0]["n"] == 1
    upgrade_to("head")
    assert run(dsn, tables)[0]["n"] == 0


def test_the_admin_becomes_the_first_user_with_the_admin_role(scratch_db):  # noqa: F811
    dsn, upgrade_to = scratch_db
    upgrade_to("0026")
    (row,) = run(dsn, "INSERT INTO admin_user (username, password_hash) VALUES ('me', 'h') RETURNING id")
    run(dsn, "INSERT INTO passkeys (user_id, credential_id, public_key) VALUES ($1, 'cred', '\\x00')", row["id"])
    run(dsn, "INSERT INTO sessions (id, user_id, csrf_token, expires_at) VALUES ('s', $1, 'c', now() + interval '1 day')", row["id"])
    upgrade_to("0027")
    (user,) = run(dsn, "SELECT id, username, role, disabled_at FROM users")
    assert (user["id"], user["username"], user["role"], user["disabled_at"]) == (row["id"], "me", "admin", None)
    # Passkeys and sessions still point at the user; new users need no password but a known role.
    assert run(dsn, "SELECT count(*) AS n FROM passkeys p JOIN users u ON u.id = p.user_id")[0]["n"] == 1
    assert run(dsn, "SELECT count(*) AS n FROM sessions s JOIN users u ON u.id = s.user_id")[0]["n"] == 1
    run(dsn, "INSERT INTO users (username, role) VALUES ('invited', 'viewer')")
    with pytest.raises(asyncpg.CheckViolationError):
        run(dsn, "INSERT INTO users (username, role) VALUES ('odd', 'owner')")
    command.downgrade(AlembicConfig(ALEMBIC_INI), "0026")
    assert [r["username"] for r in run(dsn, "SELECT username FROM admin_user")] == ["me"]
    upgrade_to("head")
    assert run(dsn, "SELECT role FROM users")[0]["role"] == "admin"


def test_marks_and_the_last_open_page_go_to_the_course_owner(scratch_db):  # noqa: F811
    dsn, upgrade_to = scratch_db
    upgrade_to("0032")
    (user,) = run(dsn, "INSERT INTO users (username, role) VALUES ('me', 'editor') RETURNING id")
    (course,) = run(dsn, "INSERT INTO courses (name, slug, owner_id) VALUES ('Segnali', 'segnali', $1) RETURNING id", user["id"])
    (lesson,) = run(dsn, "INSERT INTO lessons (course_id, number, title) VALUES ($1, 1, 'Lezione 1') RETURNING id", course["id"])
    pages = [r["id"] for r in run(dsn, """INSERT INTO lesson_pages (lesson_id, position, kind, unclear)
        VALUES ($1, 1, 'blank', false), ($1, 2, 'blank', true) RETURNING id""", lesson["id"])]
    run(dsn, "UPDATE lessons SET last_page_id = $1", pages[0])
    upgrade_to("0033")
    assert [(r["page_id"], r["user_id"]) for r in run(dsn, "SELECT * FROM lesson_marks")] == [(pages[1], user["id"])]
    assert [(r["lesson_id"], r["user_id"], r["page_id"]) for r in run(dsn, "SELECT * FROM lesson_places")] == [(lesson["id"], user["id"], pages[0])]
    command.downgrade(AlembicConfig(ALEMBIC_INI), "0032")
    assert [r["unclear"] for r in run(dsn, "SELECT unclear FROM lesson_pages ORDER BY position")] == [False, True]
    assert run(dsn, "SELECT last_page_id FROM lessons")[0]["last_page_id"] == pages[0]
    upgrade_to("head")


def test_the_readers_notes_go_and_their_table_comes_back_empty(scratch_db):  # noqa: F811
    dsn, upgrade_to = scratch_db
    tables = "SELECT count(*) AS n FROM information_schema.tables WHERE table_name = 'draft_notes'"
    upgrade_to("0034")
    (user,) = run(dsn, "INSERT INTO users (username, role) VALUES ('me', 'editor') RETURNING id")
    (course,) = run(dsn, "INSERT INTO courses (name, slug, owner_id) VALUES ('Segnali', 'segnali', $1) RETURNING id", user["id"])
    (ch,) = run(dsn, "INSERT INTO chapters (course_id, position, slug, title, path) VALUES ($1, 1, 'uno', 'Uno', 'chapters/01-uno.tex') RETURNING id",
                course["id"])
    run(dsn, "INSERT INTO draft_notes (course_id, chapter_id, author_id, kind, src, start, \"end\", body) VALUES ($1, $2, $3, 'comment', 'x', 1, 1, 'ok')",
        course["id"], ch["id"], user["id"])
    upgrade_to("0035")
    assert run(dsn, tables)[0]["n"] == 0
    command.downgrade(AlembicConfig(ALEMBIC_INI), "0034")
    assert run(dsn, "SELECT count(*) AS n FROM draft_notes")[0]["n"] == 0
    upgrade_to("head")
    assert run(dsn, tables)[0]["n"] == 0


def test_the_import_goes_and_its_tables_come_back_empty(scratch_db):  # noqa: F811
    dsn, upgrade_to = scratch_db
    tables = """SELECT count(*) AS n FROM information_schema.tables
        WHERE table_name IN ('uploads', 'source_files', 'source_links', 'ingest_items', 'ingest_figures')"""
    upgrade_to("0035")
    (user,) = run(dsn, "INSERT INTO users (username, role) VALUES ('me', 'editor') RETURNING id")
    (course,) = run(dsn, "INSERT INTO courses (name, slug, owner_id) VALUES ('Segnali', 'segnali', $1) RETURNING id", user["id"])
    run(dsn, "INSERT INTO lessons (course_id, number, title, last_result, generated_at) VALUES ($1, 1, 'Lezione 1', '{}', now())", course["id"])
    (up,) = run(dsn, "INSERT INTO uploads (status, file_count, total_size, via) VALUES ('done', 1, 10, 'lesson') RETURNING id")
    run(dsn, "INSERT INTO source_files (upload_id, name, kind, size, status) VALUES ($1, 'slide.pdf', 'pdf', 10, 'ok')", up["id"])
    run(dsn, "INSERT INTO prompts (key, version, text, active) VALUES ('notes.compose', 1, 'mine', true), ('lesson.system', 1, 'mine', true)")
    run(dsn, """INSERT INTO settings (key, value) VALUES ('roles', '{"chat": {}, "vision": {}}'), ('categorization', '{}')
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value""")
    upgrade_to("0036")
    assert run(dsn, tables)[0]["n"] == 0
    assert [r["key"] for r in run(dsn, "SELECT key FROM prompts")] == ["lesson.system"]
    assert run(dsn, "SELECT value FROM settings WHERE key = 'roles'")[0]["value"] in ({"chat": {}}, '{"chat": {}}')
    assert not run(dsn, "SELECT 1 FROM settings WHERE key = 'categorization'")
    command.downgrade(AlembicConfig(ALEMBIC_INI), "0035")
    assert run(dsn, tables)[0]["n"] == 5 and run(dsn, "SELECT count(*) AS n FROM uploads")[0]["n"] == 0
    assert run(dsn, "SELECT last_result FROM lessons")[0]["last_result"] is None
    upgrade_to("head")
    assert run(dsn, tables)[0]["n"] == 0



def test_the_retrieval_index_goes_and_comes_back_empty(scratch_db):  # noqa: F811
    dsn, upgrade_to = scratch_db
    tables = "SELECT count(*) AS n FROM information_schema.tables WHERE table_name IN ('index_chunks', 'index_state')"
    upgrade_to("0036")
    (user,) = run(dsn, "INSERT INTO users (username, role) VALUES ('me', 'editor') RETURNING id")
    (course,) = run(dsn, "INSERT INTO courses (name, slug, owner_id) VALUES ('Segnali', 'segnali', $1) RETURNING id", user["id"])
    (ch,) = run(dsn, "INSERT INTO chapters (course_id, position, slug, title, path) VALUES ($1, 1, 'uno', 'Uno', 'chapters/01-uno.tex') RETURNING id",
                course["id"])
    run(dsn, "INSERT INTO index_chunks (course_id, chapter_id, heading, text, content_hash) VALUES ($1, $2, 'Uno', 'testo', 'h')", course["id"], ch["id"])
    run(dsn, "INSERT INTO index_state (chapter_id, blob, chunks) VALUES ($1, 'b', 1)", ch["id"])
    run(dsn, "INSERT INTO settings (key, value) VALUES ('embeddings', '{}') ON CONFLICT (key) DO NOTHING")
    upgrade_to("0037")
    assert run(dsn, tables)[0]["n"] == 0
    assert not run(dsn, "SELECT 1 FROM settings WHERE key = 'embeddings'")
    command.downgrade(AlembicConfig(ALEMBIC_INI), "0036")
    assert run(dsn, tables)[0]["n"] == 2 and run(dsn, "SELECT count(*) AS n FROM index_chunks")[0]["n"] == 0
    upgrade_to("head")
    assert run(dsn, tables)[0]["n"] == 0


def test_publishing_goes_and_comes_back_off(scratch_db):  # noqa: F811
    dsn, upgrade_to = scratch_db
    upgrade_to("0037")
    (user,) = run(dsn, "INSERT INTO users (username, role) VALUES ('me', 'admin') RETURNING id")
    (course,) = run(dsn, "INSERT INTO courses (name, slug, owner_id, published) VALUES ('Segnali', 'segnali', $1, true) RETURNING id", user["id"])
    (pub,) = run(dsn, "INSERT INTO publications (course_id, title, pdf_blob, pdf_size) VALUES ($1, 'Segnali', 'b', 1) RETURNING id", course["id"])
    run(dsn, "UPDATE courses SET current_publication_id = $1", pub["id"])
    run(dsn, "INSERT INTO jobs (kind, title, status, course_id) VALUES ('publish', 'x', 'succeeded', $1)", course["id"])
    run(dsn, """INSERT INTO settings (key, value) VALUES ('site', '{"title": "Lecta", "byline": "io", "allow_indexing": true}')
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value""")
    upgrade_to("0038")
    assert run(dsn, "SELECT count(*) AS n FROM information_schema.tables WHERE table_name = 'publications'")[0]["n"] == 0
    assert run(dsn, "SELECT count(*) AS n FROM jobs WHERE kind = 'publish'")[0]["n"] == 0
    assert run(dsn, "SELECT value FROM settings WHERE key = 'site'")[0]["value"] in ({"title": "Lecta"}, '{"title": "Lecta"}')
    command.downgrade(AlembicConfig(ALEMBIC_INI), "0037")
    assert dict(run(dsn, "SELECT published, current_publication_id FROM courses")[0]) == {"published": False, "current_publication_id": None}
    upgrade_to("head")


def test_the_study_text_goes_and_the_lessons_stay(scratch_db):  # noqa: F811
    dsn, upgrade_to = scratch_db
    tables = "SELECT count(*) AS n FROM information_schema.tables WHERE table_name IN ('chapters', 'project_files', 'builds')"
    upgrade_to("0038")
    (user,) = run(dsn, "INSERT INTO users (username, role) VALUES ('me', 'admin') RETURNING id")
    (course,) = run(dsn, "INSERT INTO courses (name, slug, owner_id, guidelines, preamble_override) VALUES ('Segnali', 'segnali', $1, 'brevi', 'x') RETURNING id",
                    user["id"])
    (ch,) = run(dsn, "INSERT INTO chapters (course_id, position, slug, title, path) VALUES ($1, 1, 'uno', 'Uno', 'chapters/01-uno.tex') RETURNING id",
                course["id"])
    run(dsn, "INSERT INTO project_files (course_id, path, blob, size, is_text) VALUES ($1, 'main.tex', 'b', 1, true)", course["id"])
    run(dsn, "INSERT INTO builds (course_id, kind, status, engine, seconds, log) VALUES ($1, 'draft', 'ok', 'pdflatex', 1, '')", course["id"])
    (lesson,) = run(dsn, "INSERT INTO lessons (course_id, number, title, chapter_id) VALUES ($1, 1, 'Uno', $2) RETURNING id", course["id"], ch["id"])
    (text_chat,) = run(dsn, "INSERT INTO chat_sessions (course_id, user_id, chapter_id, title) VALUES ($1, $2, $3, 'x') RETURNING id",
                       course["id"], user["id"], ch["id"])
    (lesson_chat,) = run(dsn, "INSERT INTO chat_sessions (course_id, user_id, lesson_id, title) VALUES ($1, $2, $3, 'x') RETURNING id",
                         course["id"], user["id"], lesson["id"])
    run(dsn, """INSERT INTO chat_messages (session_id, role, content, status, tokens_in, tokens_out, cost_usd, review)
        VALUES ($1, 'assistant', 'ok', 'done', 0, 0, 0, '{"score": 7}')""", text_chat["id"])
    run(dsn, """INSERT INTO settings (key, value) VALUES ('latex', '{"engine": "xelatex"}') ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value""")
    upgrade_to("0039")
    assert run(dsn, tables)[0]["n"] == 0
    assert [r["id"] for r in run(dsn, "SELECT id FROM chat_sessions")] == [lesson_chat["id"]]
    assert run(dsn, "SELECT count(*) AS n FROM chat_messages")[0]["n"] == 0
    assert [r["title"] for r in run(dsn, "SELECT title FROM lessons")] == ["Uno"]
    assert run(dsn, "SELECT count(*) AS n FROM settings WHERE key IN ('latex', 'template')")[0]["n"] == 0
    command.downgrade(AlembicConfig(ALEMBIC_INI), "0038")
    assert run(dsn, tables)[0]["n"] == 3
    assert dict(run(dsn, "SELECT guidelines, engine FROM courses")[0]) == {"guidelines": None, "engine": None}
    assert dict(run(dsn, "SELECT chapter_id FROM lessons")[0]) == {"chapter_id": None}
    upgrade_to("head")
    assert run(dsn, tables)[0]["n"] == 0


def test_the_job_queue_goes_and_the_cost_log_stays(scratch_db):  # noqa: F811
    dsn, upgrade_to = scratch_db
    tables = "SELECT count(*) AS n FROM information_schema.tables WHERE table_name IN ('jobs', 'job_logs', 'job_steps')"
    upgrade_to("0039")
    (job,) = run(dsn, "INSERT INTO jobs (kind, title, status) VALUES ('demo.sleep', 'x', 'succeeded') RETURNING id")
    run(dsn, "INSERT INTO job_logs (job_id, level, message) VALUES ($1, 'info', 'ok')", job["id"])
    run(dsn, "INSERT INTO job_steps (job_id, key, result) VALUES ($1, 'a', '1')", job["id"])
    run(dsn, """INSERT INTO audit_log (provider_name, provider_type, model, status, tokens_in, tokens_out, cost_usd, duration_ms, job_id)
        VALUES ('p', 'fake', 'm', 'ok', 1, 1, 0.5, 1, $1)""", job["id"])
    upgrade_to("0040")
    assert run(dsn, tables)[0]["n"] == 0
    assert dict(run(dsn, "SELECT job_id, cost_usd FROM audit_log")[0]) == {"job_id": job["id"], "cost_usd": 0.5}
    command.downgrade(AlembicConfig(ALEMBIC_INI), "0039")
    assert run(dsn, tables)[0]["n"] == 3
    assert run(dsn, "SELECT count(*) AS n FROM jobs")[0]["n"] == 0
    upgrade_to("head")
    assert run(dsn, tables)[0]["n"] == 0
