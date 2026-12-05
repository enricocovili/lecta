"""A course can be linked to its git repository on Forgejo (docs/REPOSITORY.md)

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-05 19:00:00
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = '0041'
down_revision = '0040'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('courses', sa.Column('repo', sa.String(length=200), nullable=True))


def downgrade() -> None:
    op.drop_column('courses', 'repo')
