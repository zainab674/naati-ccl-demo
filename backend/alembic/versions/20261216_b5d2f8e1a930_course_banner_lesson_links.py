"""course banner image; lesson "Links and Downloads" (files and URLs) replace the single PDF handout

Revision ID: b5d2f8e1a930
Revises: e3b7c2a9d416
Create Date: 2026-12-16 10:00:00.000000
"""
import uuid
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b5d2f8e1a930'
down_revision: Union[str, None] = 'e3b7c2a9d416'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('courses', sa.Column('banner_key', sa.String(length=400), server_default='', nullable=False))
    links = op.create_table('lesson_links',
        sa.Column('lesson_id', sa.Uuid(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('label', sa.String(length=200), nullable=False),
        sa.Column('url', sa.String(length=1000), nullable=False),
        sa.Column('file_key', sa.String(length=400), nullable=False),
        sa.Column('file_name', sa.String(length=255), nullable=False),
        sa.Column('file_size', sa.Integer(), nullable=False),
        sa.Column('content_type', sa.String(length=100), nullable=False),
        sa.Column('source_url', sa.String(length=1000), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['lesson_id'], ['lessons.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_lesson_links_lesson_id'), 'lesson_links', ['lesson_id'], unique=False)

    # Each lesson's PDF handout becomes its first link; the stored file stays where it is.
    conn = op.get_bind()
    now = datetime.now(timezone.utc)
    rows = conn.execute(sa.text("SELECT id, pdf_key, pdf_name, pdf_size, pdf_source_url FROM lessons WHERE pdf_key <> ''"))
    op.bulk_insert(links, [
        {"id": uuid.uuid4(), "lesson_id": r.id, "sort_order": 0, "label": "", "url": "", "file_key": r.pdf_key,
         "file_name": r.pdf_name, "file_size": r.pdf_size, "content_type": "application/pdf",
         "source_url": r.pdf_source_url, "created_at": now, "updated_at": now}
        for r in rows])

    with op.batch_alter_table('lessons') as batch:
        batch.drop_column('pdf_key')
        batch.drop_column('pdf_name')
        batch.drop_column('pdf_size')
        batch.drop_column('pdf_source_url')


def downgrade() -> None:
    with op.batch_alter_table('lessons') as batch:
        batch.add_column(sa.Column('pdf_key', sa.String(length=400), server_default='', nullable=False))
        batch.add_column(sa.Column('pdf_name', sa.String(length=255), server_default='', nullable=False))
        batch.add_column(sa.Column('pdf_size', sa.Integer(), server_default='0', nullable=False))
        batch.add_column(sa.Column('pdf_source_url', sa.String(length=1000), server_default='', nullable=False))
    # Only the first stored file of each lesson goes back; URL links are lost.
    op.execute("""UPDATE lessons SET pdf_key = l.file_key, pdf_name = l.file_name, pdf_size = l.file_size,
                  pdf_source_url = l.source_url
                  FROM (SELECT DISTINCT ON (lesson_id) lesson_id, file_key, file_name, file_size, source_url
                        FROM lesson_links WHERE file_key <> '' ORDER BY lesson_id, sort_order) l
                  WHERE lessons.id = l.lesson_id""")
    op.drop_index(op.f('ix_lesson_links_lesson_id'), table_name='lesson_links')
    op.drop_table('lesson_links')
    op.drop_column('courses', 'banner_key')
