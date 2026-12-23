"""A Full Mock Test for every language whose dialogues were published after b8e2d5f1c947 ran.

Publishing now adds it by itself (services/mock_tests.ensure_mock_tests); this covers what is already published.

Revision ID: d3f7b1c8a426
Revises: c5e9a1d7b382
Create Date: 2026-12-23
"""
import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "d3f7b1c8a426"
down_revision = "c5e9a1d7b382"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn, now = op.get_bind(), datetime.now(timezone.utc)
    mocks = sa.table("mock_tests", sa.column("id", sa.Uuid), sa.column("key"), sa.column("title"),
                     sa.column("language_pair_id", sa.Uuid), sa.column("status"), sa.column("is_free", sa.Boolean),
                     sa.column("plan_keys", sa.JSON), sa.column("sort_order", sa.Integer), sa.column("settings", sa.JSON),
                     sa.column("created_at", sa.DateTime(timezone=True)), sa.column("updated_at", sa.DateTime(timezone=True)))
    pairs = conn.execute(sa.text(
        "SELECT p.id, l.code FROM language_pairs p JOIN languages l ON l.id = p.lote_language_id "
        "WHERE (SELECT count(*) FROM dialogues d WHERE d.language_pair_id = p.id AND d.status = 'Published') >= 2 "
        "AND NOT EXISTS (SELECT 1 FROM mock_tests m WHERE m.language_pair_id = p.id)")).all()
    taken = set(conn.execute(sa.text("SELECT key FROM mock_tests")).scalars())
    for p in pairs:
        key = f"full-mock-{p.code}"
        if key in taken:
            key += f"-{uuid.uuid4().hex[:6]}"
        taken.add(key)
        op.bulk_insert(mocks, [{"id": uuid.uuid4(), "key": key, "title": "Full Mock Test", "language_pair_id": p.id,
                                "status": "Published", "is_free": False, "plan_keys": [], "sort_order": 0,
                                "settings": {}, "created_at": now, "updated_at": now}])


def downgrade() -> None:
    """Data only: the mock tests stay, students may have sat them."""
