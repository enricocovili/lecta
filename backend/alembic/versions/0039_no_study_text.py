"""No more study text: the chapters, the LaTeX projects, their builds and the course assistant are gone

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-05 18:00:00

The chapters, the files of every course's LaTeX project and the builds are dropped with their tables (counted in the
log), with the courses' preamble, engine and writing guidelines, the lessons' chapter, the LaTeX and template settings,
the conversations about the course's text (neither a lesson's nor a lab's: deleted with their messages) and the edited
versions of the course assistant's prompts. The downgrade makes the empty tables and the columns again. The files the
projects kept in the blob store and the build directories under latex-work are not touched.
"""
from __future__ import annotations

import logging

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0039'
down_revision = '0038'
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

PROMPTS = ('agent.system', 'agent.review')


def _drop(bind, sql: str, what: str) -> None:
    n = bind.execute(sa.text(sql)).rowcount
    if n:
        log.warning("0039: %s %s", n, what)


def upgrade() -> None:
    bind = op.get_bind()
    _drop(bind, "DELETE FROM chat_sessions WHERE lab_id IS NULL AND lesson_id IS NULL", "conversation(s) with the course assistant are deleted")
    n = bind.execute(sa.text("DELETE FROM prompts WHERE key = ANY(:keys)"), {"keys": list(PROMPTS)}).rowcount
    if n:
        log.warning("0039: %s edited version(s) of the course assistant's prompts are dropped", n)
    op.drop_column('chat_sessions', 'chapter_id')
    op.drop_column('chat_messages', 'review')
    op.drop_constraint('fk_lessons_chapter', 'lessons', type_='foreignkey')
    op.drop_column('lessons', 'chapter_id')
    for t, what in (('chapters', 'chapter(s)'), ('project_files', 'file(s) of the LaTeX projects'), ('builds', 'build(s)')):
        n = bind.execute(sa.text(f"SELECT count(*) FROM {t}")).scalar_one()
        if n:
            log.warning("0039: %s %s are dropped", n, what)
    op.drop_table('builds')
    op.drop_table('project_files')
    op.drop_table('chapters')
    n = bind.execute(sa.text("SELECT count(*) FROM courses WHERE preamble_override IS NOT NULL OR guidelines IS NOT NULL")).scalar_one()
    if n:
        log.warning("0039: the preamble or the writing guidelines of %s course(s) are dropped", n)
    for col in ('preamble_override', 'engine', 'guidelines'):
        op.drop_column('courses', col)
    op.execute("DELETE FROM settings WHERE key IN ('latex', 'template')")


def downgrade() -> None:
    op.add_column('courses', sa.Column('guidelines', sa.Text(), nullable=True))
    op.add_column('courses', sa.Column('engine', sa.String(16), nullable=True))
    op.add_column('courses', sa.Column('preamble_override', sa.Text(), nullable=True))
    op.create_table(
        'chapters',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('course_id', sa.Integer(), sa.ForeignKey('courses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('slug', sa.String(120), nullable=False),
        sa.Column('title', sa.String(300), nullable=False),
        sa.Column('path', sa.String(300), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.UniqueConstraint('course_id', 'slug'),
    )
    op.create_index('ix_chapters_course_id', 'chapters', ['course_id'])
    op.create_table(
        'project_files',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('course_id', sa.Integer(), sa.ForeignKey('courses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('path', sa.String(300), nullable=False),
        sa.Column('blob', sa.String(64), nullable=False),
        sa.Column('size', sa.BigInteger(), nullable=False),
        sa.Column('is_text', sa.Boolean(), nullable=False),
        sa.Column('text_content', sa.Text(), nullable=True),
        sa.Column('tsv', postgresql.TSVECTOR(), nullable=True),
        sa.Column('meta', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.UniqueConstraint('course_id', 'path'),
    )
    op.create_index('ix_project_files_course_id', 'project_files', ['course_id'])
    op.create_index('ix_project_files_tsv', 'project_files', ['tsv'], postgresql_using='gin')
    op.create_table(
        'builds',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('course_id', sa.Integer(), sa.ForeignKey('courses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('engine', sa.String(16), nullable=False),
        sa.Column('includeonly', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('seconds', sa.Float(), nullable=False),
        sa.Column('diagnostics', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('figures', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('log', sa.Text(), nullable=False),
        sa.Column('pdf_path', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.create_index('ix_builds_course_kind', 'builds', ['course_id', 'kind', 'id'])
    op.add_column('lessons', sa.Column('chapter_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_lessons_chapter', 'lessons', 'chapters', ['chapter_id'], ['id'], ondelete='SET NULL')
    op.add_column('chat_messages', sa.Column('review', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('chat_sessions', sa.Column('chapter_id', sa.Integer(), sa.ForeignKey('chapters.id', ondelete='SET NULL'), nullable=True))
