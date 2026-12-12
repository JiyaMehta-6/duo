"""phase 9 release tracking columns

Revision ID: c4f8a21d9b52
Revises: 871f213c5b30
Create Date: 2026-12-11 11:30:00.000000

"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = 'c4f8a21d9b52'
down_revision: str | None = '871f213c5b30'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('feature_requests', schema=None) as batch_op:
        batch_op.add_column(sa.Column('feature_key', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('released_on', sa.Date(), nullable=True))
        batch_op.create_index('ix_feature_requests_feature_key', ['feature_key'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('feature_requests', schema=None) as batch_op:
        batch_op.drop_index('ix_feature_requests_feature_key')
        batch_op.drop_column('released_on')
        batch_op.drop_column('feature_key')
