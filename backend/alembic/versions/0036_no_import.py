"""No more «Integra appunti»: the import's uploads, source files, manifests and figures are gone

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-05 14:00:00

The rows still stored are dropped with their tables (counted in the log), with the lessons' last import result, the edited
versions of the import's prompts and the settings of its models and steps; the downgrade makes the empty tables and columns again. The files the
imports left in the blob store and under data/uploads/<n> are not touched.
"""
from __future__ import annotations

import logging

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0036'
down_revision = '0035'
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLES = ('ingest_figures', 'ingest_items', 'source_links', 'source_files', 'uploads')
PROMPTS = ('read.pages', 'read.handwriting', 'notes.compose', 'notes.fix', 'classify.place')


def upgrade() -> None:
    bind = op.get_bind()
    for t in TABLES:
        n = bind.execute(sa.text(f"SELECT count(*) FROM {t}")).scalar_one()
        if n:
            log.warning("0036: %s row(s) of %s are dropped", n, t)
        op.drop_table(t)
    n = bind.execute(sa.text("DELETE FROM prompts WHERE key = ANY(:keys)"), {"keys": list(PROMPTS)}).rowcount
    if n:
        log.warning("0036: %s edited version(s) of the import's prompts are dropped", n)
    # Settings of the removed roles and steps.
    op.execute("DELETE FROM settings WHERE key = 'categorization'")
    op.execute("UPDATE settings SET value = value - 'vision' - 'handwriting' - 'writing' - 'classification' WHERE key = 'roles'")
    op.execute("UPDATE settings SET value = value - 'chunk_pages' - 'chunk_chars' WHERE key = 'ai'")
    op.drop_column('lessons', 'last_result')
    op.drop_column('lessons', 'generated_at')


def downgrade() -> None:
    op.add_column('lessons', sa.Column('generated_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('lessons', sa.Column('last_result', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.create_table(
        'uploads',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('target_course_id', sa.Integer(), sa.ForeignKey('courses.id', ondelete='SET NULL'), nullable=True),
        sa.Column('target_chapter_id', sa.Integer(), sa.ForeignKey('chapters.id', ondelete='SET NULL'), nullable=True),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('job_id', sa.BigInteger(), nullable=True),
        sa.Column('file_count', sa.Integer(), nullable=False),
        sa.Column('total_size', sa.BigInteger(), nullable=False),
        sa.Column('via', sa.String(20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.create_table(
        'source_files',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('upload_id', sa.Integer(), sa.ForeignKey('uploads.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('mime', sa.String(100), nullable=True),
        sa.Column('size', sa.BigInteger(), nullable=False),
        sa.Column('blob', sa.String(64), nullable=True),
        sa.Column('pages', sa.Integer(), nullable=True),
        sa.Column('language', sa.String(8), nullable=True),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('reason', sa.Text(), nullable=True),
        sa.Column('meta', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.create_index('ix_source_files_upload_id', 'source_files', ['upload_id'])
    op.create_table(
        'source_links',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('source_file_id', sa.Integer(), sa.ForeignKey('source_files.id', ondelete='CASCADE'), nullable=False),
        sa.Column('course_id', sa.Integer(), sa.ForeignKey('courses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('chapter_id', sa.Integer(), sa.ForeignKey('chapters.id', ondelete='SET NULL'), nullable=True),
        sa.Column('job_id', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.UniqueConstraint('source_file_id', 'course_id', 'chapter_id'),
    )
    op.create_index('ix_source_links_course_id', 'source_links', ['course_id'])
    op.create_index('ix_source_links_source_file_id', 'source_links', ['source_file_id'])
    op.create_table(
        'ingest_items',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('job_id', sa.BigInteger(), nullable=False),
        sa.Column('upload_id', sa.Integer(), nullable=False),
        sa.Column('source_file_id', sa.Integer(), nullable=False),
        sa.Column('page', sa.Integer(), nullable=True),
        sa.Column('key', sa.String(40), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('kind_source', sa.String(10), nullable=False),
        sa.Column('label', sa.Text(), nullable=False),
        sa.Column('text', sa.Text(), nullable=True),
        sa.Column('latex', sa.Text(), nullable=True),
        sa.Column('annotations', sa.Text(), nullable=True),
        sa.Column('title', sa.Text(), nullable=True),
        sa.Column('image_blob', sa.String(64), nullable=True),
        sa.Column('preview_blob', sa.String(64), nullable=True),
        sa.Column('width', sa.Integer(), nullable=True),
        sa.Column('height', sa.Integer(), nullable=True),
        sa.Column('language', sa.String(8), nullable=True),
        sa.Column('group_key', sa.String(40), nullable=True),
        sa.Column('meta', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.UniqueConstraint('job_id', 'key'),
    )
    op.create_index('ix_ingest_items_job_id', 'ingest_items', ['job_id'])
    op.create_index('ix_ingest_items_upload_id', 'ingest_items', ['upload_id'])
    op.create_table(
        'ingest_figures',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('job_id', sa.BigInteger(), nullable=False),
        sa.Column('item_id', sa.Integer(), nullable=True),
        sa.Column('key', sa.String(60), nullable=False),
        sa.Column('origin', sa.String(20), nullable=False),
        sa.Column('source_ref', sa.Text(), nullable=False),
        sa.Column('crop_blob', sa.String(64), nullable=True),
        sa.Column('code_text', sa.Text(), nullable=True),
        sa.Column('bbox', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('description_ref', sa.Text(), nullable=True),
        sa.Column('classification', sa.String(20), nullable=True),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('code', sa.Text(), nullable=True),
        sa.Column('latex_inline', sa.Text(), nullable=True),
        sa.Column('caption', sa.Text(), nullable=True),
        sa.Column('render_blob', sa.String(64), nullable=True),
        sa.Column('iterations', sa.Integer(), nullable=False),
        sa.Column('log', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('group_key', sa.String(40), nullable=True),
        sa.Column('path', sa.Text(), nullable=True),
        sa.UniqueConstraint('job_id', 'key'),
    )
    op.create_index('ix_ingest_figures_job_id', 'ingest_figures', ['job_id'])
