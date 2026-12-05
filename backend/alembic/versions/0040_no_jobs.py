"""No job queue: the jobs, their logs and their memoised steps are gone

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-05 18:00:00

Nothing enqueues a job any more (the import, the index, publishing and compiling are gone), so the worker goes with
the tables it worked on. The rows still stored are dropped (counted in the log); `audit_log.job_id` stays, as history
of the calls made for a job. The downgrade makes the empty tables again.
"""
from __future__ import annotations

import logging

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0040'
down_revision = '0039'
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    bind = op.get_bind()
    for t in ('job_steps', 'job_logs', 'jobs'):
        n = bind.execute(sa.text(f"SELECT count(*) FROM {t}")).scalar_one()
        if n:
            log.warning("0040: %s row(s) of %s are dropped", n, t)
        op.drop_table(t)


def downgrade() -> None:
    op.create_table(
        'jobs',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('kind', sa.String(50), nullable=False),
        sa.Column('title', sa.String(300), nullable=False),
        sa.Column('status', sa.String(20), server_default='queued', nullable=False),
        sa.Column('priority', sa.Integer(), server_default='5', nullable=False),
        sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('progress', sa.Float(), server_default='0', nullable=False),
        sa.Column('progress_text', sa.Text(), server_default='', nullable=False),
        sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
        sa.Column('cancel_requested', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('course_id', sa.Integer(), sa.ForeignKey('courses.id', ondelete='SET NULL'), nullable=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('parent_id', sa.BigInteger(), nullable=True),
        sa.Column('cost_usd', sa.Float(), server_default='0', nullable=False),
        sa.Column('tokens_in', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('tokens_out', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('heartbeat_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_jobs_claim', 'jobs', ['status', 'priority', 'id'])
    op.create_index('ix_jobs_user_id', 'jobs', ['user_id'])
    op.create_table(
        'job_logs',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('job_id', sa.BigInteger(), sa.ForeignKey('jobs.id', ondelete='CASCADE'), nullable=False),
        sa.Column('ts', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('level', sa.String(10), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('context', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_index('ix_job_logs_job_id', 'job_logs', ['job_id'])
    op.create_table(
        'job_steps',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('job_id', sa.BigInteger(), sa.ForeignKey('jobs.id', ondelete='CASCADE'), nullable=False),
        sa.Column('key', sa.String(300), nullable=False),
        sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.UniqueConstraint('job_id', 'key'),
    )
    op.create_index('ix_job_steps_job_id', 'job_steps', ['job_id'])
