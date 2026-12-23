"""Course ratings and reviews from students (client, 23 December).

Revision ID: e9b4c6d2a735
Revises: d3f7b1c8a426
Create Date: 2026-12-23
"""
import sqlalchemy as sa
from alembic import op

revision = "e9b4c6d2a735"
down_revision = "d3f7b1c8a426"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "course_reviews",
        sa.Column("course_id", sa.Uuid(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("review", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("course_id", "user_id"))
    op.create_index("ix_course_reviews_course_id", "course_reviews", ["course_id"])
    op.create_index("ix_course_reviews_user_id", "course_reviews", ["user_id"])


def downgrade() -> None:
    op.drop_table("course_reviews")
