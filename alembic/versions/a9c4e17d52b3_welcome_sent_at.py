"""welcome_sent_at on users

Revision ID: a9c4e17d52b3
Revises: f3d8b21c6a07
Create Date: 2026-12-01 17:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a9c4e17d52b3'
down_revision: Union[str, None] = 'f3d8b21c6a07'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Additive only: nullable column, existing rows untouched.
    op.add_column('users', sa.Column('welcome_sent_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'welcome_sent_at')
