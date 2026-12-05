"""No more publishing: the public site, the published PDFs and the «published» switch of the courses are gone

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-05 18:00:00

The publications still stored are dropped with their table (counted in the log; their PDFs stay in the blob store),
with the courses' publishing columns, the publish jobs and builds, and the public site's settings but its title. The
downgrade makes the empty table and the columns again: every course comes back unpublished.
"""
from __future__ import annotations

import logging

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0038'
down_revision = '0037'
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    bind = op.get_bind()
    n = bind.execute(sa.text("SELECT count(*) FROM courses WHERE published")).scalar_one()
    if n:
        log.warning("0038: %s published course(s) are private from now on; their publications are dropped", n)
    op.drop_table('publications')
    op.drop_column('courses', 'published')
    op.drop_column('courses', 'current_publication_id')
    op.drop_column('courses', 'publish_requested_at')
    op.execute("DELETE FROM jobs WHERE kind = 'publish' AND status NOT IN ('queued', 'running')")
    op.execute("UPDATE jobs SET status = 'cancelled', finished_at = now() WHERE kind = 'publish' AND status IN ('queued', 'running')")
    op.execute("DELETE FROM builds WHERE kind = 'publish'")
    op.execute("UPDATE settings SET value = value - 'description' - 'byline' - 'allow_indexing' WHERE key = 'site'")


def downgrade() -> None:
    op.add_column('courses', sa.Column('publish_requested_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('courses', sa.Column('current_publication_id', sa.Integer(), nullable=True))
    op.add_column('courses', sa.Column('published', sa.Boolean(), server_default='false', nullable=False))
    op.create_table(
        'publications',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('course_id', sa.Integer(), sa.ForeignKey('courses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('pdf_blob', sa.String(64), nullable=False),
        sa.Column('pdf_size', sa.BigInteger(), nullable=False),
        sa.Column('chapters', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('source_blob', sa.String(64), nullable=True),
        sa.Column('source_size', sa.BigInteger(), nullable=True),
    )
    op.create_index('ix_publications_course_id', 'publications', ['course_id'], unique=True)
