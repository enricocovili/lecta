"""What each lesson last sent to its course's repository: the folder, the files with the hash of what they were made
from and their git blob, the commit (docs/REPOSITORY.md)

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-05 20:00:00
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0042'
down_revision = '0041'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'lesson_repo',
        sa.Column('lesson_id', sa.Integer(), sa.ForeignKey('lessons.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('repo', sa.String(length=200), nullable=False),
        sa.Column('folder', sa.String(length=300), nullable=False),
        sa.Column('files', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('commit', sa.String(length=64), nullable=True),
        sa.Column('pushed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('pushed_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
    )


def downgrade() -> None:
    op.drop_table('lesson_repo')
