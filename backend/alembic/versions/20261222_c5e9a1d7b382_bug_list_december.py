"""Client bug list of 22 December: invalid responses, mistakes charged once, time in the player, one-off
plans, the empty duplicate topic.

Revision ID: c5e9a1d7b382
Revises: b8e2d5f1c947
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op

revision = "c5e9a1d7b382"
down_revision = "b8e2d5f1c947"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("segment_attempts", sa.Column("invalid_reason", sa.Text(), nullable=False, server_default=""))
    op.add_column("accuracy_completeness_evaluations",
                  sa.Column("charged", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("dialogue_attempts", sa.Column("active_seconds", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("mock_test_attempts", sa.Column("active_seconds", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("plans", sa.Column("access_days", sa.Integer(), nullable=True))
    # The dialogue import uses "Immigration and Settlement"; the seeded "Immigration" was a duplicate with nothing in it.
    op.execute("DELETE FROM topics t WHERE t.name = 'Immigration' "
               "AND NOT EXISTS (SELECT 1 FROM dialogues d WHERE d.topic_id = t.id) "
               "AND NOT EXISTS (SELECT 1 FROM resources r WHERE r.topic_id = t.id)")


def downgrade() -> None:
    op.drop_column("plans", "access_days")
    op.drop_column("mock_test_attempts", "active_seconds")
    op.drop_column("dialogue_attempts", "active_seconds")
    op.drop_column("accuracy_completeness_evaluations", "charged")
    op.drop_column("segment_attempts", "invalid_reason")
