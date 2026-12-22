"""Mock tests draw random dialogues instead of listing fixed ones; dialogue introductions get a waveform.

Revision ID: b8e2d5f1c947
Revises: a7c3e9f1b254
Create Date: 2026-12-22
"""
import uuid
from datetime import datetime, timedelta, timezone

import sqlalchemy as sa
from alembic import op

revision = "b8e2d5f1c947"
down_revision = "a7c3e9f1b254"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("dialogues", sa.Column("intro_waveform_image", sa.String(300), nullable=False, server_default=""))
    op.drop_table("mock_test_dialogues")

    conn, now = op.get_bind(), datetime.now(timezone.utc)
    # A language with enough published dialogues but no mock test gets one, so students can sit a mock test straight away.
    mocks = sa.table("mock_tests", sa.column("id", sa.Uuid), sa.column("key"), sa.column("title"),
                     sa.column("language_pair_id", sa.Uuid), sa.column("status"), sa.column("is_free", sa.Boolean),
                     sa.column("plan_keys", sa.JSON), sa.column("sort_order", sa.Integer), sa.column("settings", sa.JSON),
                     sa.column("created_at", sa.DateTime(timezone=True)), sa.column("updated_at", sa.DateTime(timezone=True)))
    pairs = conn.execute(sa.text(
        "SELECT p.id, l.code FROM language_pairs p JOIN languages l ON l.id = p.lote_language_id "
        "WHERE (SELECT count(*) FROM dialogues d WHERE d.language_pair_id = p.id AND d.status = 'Published') >= 2 "
        "AND NOT EXISTS (SELECT 1 FROM mock_tests m WHERE m.language_pair_id = p.id)")).all()
    if pairs:
        op.bulk_insert(mocks, [{"id": uuid.uuid4(), "key": f"full-mock-{p.code}", "title": "Full Mock Test",
                                "language_pair_id": p.id, "status": "Published", "is_free": False, "plan_keys": [],
                                "sort_order": 0, "settings": {}, "created_at": now, "updated_at": now} for p in pairs])

    # Draw the waveform of introductions packaged earlier. Delayed, so a worker of the previous release that is still
    # running during the deploy does not claim a job it does not know.
    jobs = sa.table("jobs", sa.column("id", sa.Uuid), sa.column("kind"), sa.column("payload", sa.JSON), sa.column("status"),
                    sa.column("attempts", sa.Integer), sa.column("max_attempts", sa.Integer),
                    sa.column("run_after", sa.DateTime(timezone=True)), sa.column("last_error"),
                    sa.column("created_at", sa.DateTime(timezone=True)), sa.column("updated_at", sa.DateTime(timezone=True)))
    ready = conn.execute(sa.text("SELECT id FROM dialogues WHERE intro_media_status = 'ready'")).all()
    if ready:
        op.bulk_insert(jobs, [{"id": uuid.uuid4(), "kind": "draw_intro_waveform", "payload": {"dialogue_id": str(d.id)},
                               "status": "queued", "attempts": 0, "max_attempts": 3, "run_after": now + timedelta(minutes=5),
                               "last_error": "", "created_at": now, "updated_at": now} for d in ready])


def downgrade() -> None:
    """The assignments themselves are gone: the table comes back empty."""
    op.create_table(
        "mock_test_dialogues",
        sa.Column("mock_test_id", sa.Uuid(), sa.ForeignKey("mock_tests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dialogue_id", sa.Uuid(), sa.ForeignKey("dialogues.id"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("mock_test_id", "position"))
    op.drop_column("dialogues", "intro_waveform_image")
