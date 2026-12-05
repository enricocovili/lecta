"""No more readers' notes: comments and suggestions on the blocks of a published course are gone

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-05 12:00:00

The notes still stored are dropped with the table (counted in the log); the downgrade makes the empty table again.
"""
from __future__ import annotations

import logging

import sqlalchemy as sa
from alembic import op

revision = '0035'
down_revision = '0034'
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    n = op.get_bind().execute(sa.text("SELECT count(*) FROM draft_notes")).scalar_one()
    if n:
        log.warning("0035: %s readers' note(s) are dropped", n)
    op.drop_table('draft_notes')


def downgrade() -> None:
    op.create_table(
        'draft_notes',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('course_id', sa.Integer(), sa.ForeignKey('courses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('chapter_id', sa.Integer(), sa.ForeignKey('chapters.id', ondelete='CASCADE'), nullable=False),
        sa.Column('author_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.String(16), nullable=False),
        sa.Column('src', sa.Text(), nullable=False),
        sa.Column('start', sa.Integer(), nullable=False),
        sa.Column('end', sa.Integer(), nullable=False),
        sa.Column('body', sa.Text(), nullable=False, server_default=''),
        sa.Column('proposed', sa.Text(), nullable=True),
        sa.Column('status', sa.String(16), nullable=False, server_default='open'),
        sa.Column('resolved_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('comment', 'suggestion')", name='ck_draft_notes_kind'),
        sa.CheckConstraint("status IN ('open', 'accepted', 'rejected', 'resolved')", name='ck_draft_notes_status'),
        sa.CheckConstraint("kind = 'comment' OR proposed IS NOT NULL", name='ck_draft_notes_proposed'),
    )
    op.create_index('ix_draft_notes_chapter', 'draft_notes', ['chapter_id', 'status'])
    op.create_index('ix_draft_notes_course', 'draft_notes', ['course_id', 'status'])
    op.create_index('ix_draft_notes_author_id', 'draft_notes', ['author_id'])
