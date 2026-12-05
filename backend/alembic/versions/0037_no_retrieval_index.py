"""No more retrieval index: the chapters' chunks, their embeddings and the embeddings settings are gone

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-05 16:00:00

The index is derived from the chapters, so nothing is lost; the downgrade makes the empty tables again (the worker
of that version rebuilds them). The `vector` extension stays in the database.
"""
from __future__ import annotations

import logging

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0037'
down_revision = '0036'
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    n = op.get_bind().execute(sa.text("SELECT count(*) FROM index_chunks")).scalar_one()
    if n:
        log.info("0037: %s indexed chunk(s) are dropped", n)
    op.drop_table('index_state')
    op.drop_table('index_chunks')
    op.execute("DELETE FROM settings WHERE key = 'embeddings'")
    op.execute("DELETE FROM jobs WHERE kind IN ('index.rebuild', 'embeddings.benchmark') AND status NOT IN ('queued', 'running')")
    op.execute("UPDATE jobs SET status = 'cancelled', finished_at = now() WHERE kind IN ('index.rebuild', 'embeddings.benchmark') AND status IN ('queued', 'running')")


def downgrade() -> None:
    op.create_table(
        'index_chunks',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('course_id', sa.Integer(), sa.ForeignKey('courses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('chapter_id', sa.Integer(), sa.ForeignKey('chapters.id', ondelete='CASCADE'), nullable=False),
        sa.Column('heading', sa.Text(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('content_hash', sa.String(64), nullable=False),
        sa.Column('tsv', postgresql.TSVECTOR(), nullable=True),
        sa.Column('model', sa.String(200), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.execute("ALTER TABLE index_chunks ADD COLUMN embedding vector(384)")
    op.create_index('ix_index_chunks_chapter_id', 'index_chunks', ['chapter_id'])
    op.create_index('ix_index_chunks_course_id', 'index_chunks', ['course_id'])
    op.create_index('ix_index_chunks_tsv', 'index_chunks', ['tsv'], postgresql_using='gin')
    op.execute("CREATE INDEX ix_index_chunks_embedding ON index_chunks USING hnsw (embedding vector_cosine_ops)")
    op.create_table(
        'index_state',
        sa.Column('chapter_id', sa.Integer(), sa.ForeignKey('chapters.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('blob', sa.String(64), nullable=False),
        sa.Column('model', sa.String(200), nullable=True),
        sa.Column('chunks', sa.Integer(), nullable=False),
        sa.Column('indexed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
