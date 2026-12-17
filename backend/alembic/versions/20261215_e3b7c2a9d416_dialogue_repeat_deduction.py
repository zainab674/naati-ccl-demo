"""dialogue repeat deduction (unlimited repeats, penalty beyond the free ones)

Revision ID: e3b7c2a9d416
Revises: c4e8a1f7d352
Create Date: 2026-12-15 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e3b7c2a9d416'
down_revision: Union[str, None] = 'c4e8a1f7d352'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('dialogue_attempts', sa.Column('repeat_deduction', sa.Float(), server_default='0', nullable=False))


def downgrade() -> None:
    op.drop_column('dialogue_attempts', 'repeat_deduction')
