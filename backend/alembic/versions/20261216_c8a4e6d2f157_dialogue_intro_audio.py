"""dialogue introduction audio, played once at the start of Segment 1; play grants know which audio they unlock

Revision ID: c8a4e6d2f157
Revises: b5d2f8e1a930
Create Date: 2026-12-16 14:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c8a4e6d2f157'
down_revision: Union[str, None] = 'b5d2f8e1a930'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('dialogues', sa.Column('intro_source_url', sa.String(length=1000), server_default='', nullable=False))
    op.add_column('dialogues', sa.Column('intro_audio_file', sa.String(length=300), server_default='', nullable=False))
    op.add_column('dialogues', sa.Column('intro_audio_hash', sa.String(length=64), server_default='', nullable=False))
    op.add_column('dialogues', sa.Column('intro_media_status', sa.String(length=20), server_default='', nullable=False))
    op.add_column('dialogues', sa.Column('intro_media_error', sa.Text(), server_default='', nullable=False))
    op.add_column('dialogues', sa.Column('intro_duration_seconds', sa.Float(), nullable=True))
    op.add_column('play_grants', sa.Column('part', sa.String(length=10), server_default='segment', nullable=False))


def downgrade() -> None:
    op.drop_column('play_grants', 'part')
    for col in ('intro_duration_seconds', 'intro_media_error', 'intro_media_status', 'intro_audio_hash',
                'intro_audio_file', 'intro_source_url'):
        op.drop_column('dialogues', col)
