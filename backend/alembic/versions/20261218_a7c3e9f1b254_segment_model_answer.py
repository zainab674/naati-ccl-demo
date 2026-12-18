"""Segments keep the script's model answer and the review state of AI-split meaning units.

Revision ID: a7c3e9f1b254
Revises: f4a8c2d6e913
Create Date: 2026-12-18
"""
import sqlalchemy as sa
from alembic import op

revision = "a7c3e9f1b254"
down_revision = "f4a8c2d6e913"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("segments", sa.Column("model_answer", sa.Text(), nullable=False, server_default=""))
    # Existing meaning units were written by hand or imported from CSV: already reviewed.
    op.add_column("segments", sa.Column("mu_status", sa.String(20), nullable=False, server_default="reviewed"))
    op.add_column("segments", sa.Column("mu_error", sa.Text(), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("segments", "mu_error")
    op.drop_column("segments", "mu_status")
    op.drop_column("segments", "model_answer")
