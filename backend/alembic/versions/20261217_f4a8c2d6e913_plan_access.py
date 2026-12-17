"""Plan-specific access: content items list the plans that unlock them; a student's access names its plan.

Revision ID: f4a8c2d6e913
Revises: d2f9b4a7c613
Create Date: 2026-12-17
"""
import sqlalchemy as sa
from alembic import op

revision = "f4a8c2d6e913"
down_revision = "d2f9b4a7c613"
branch_labels = None
depends_on = None

TABLES = ("dialogues", "mock_tests", "courses", "lessons", "resources")


def upgrade() -> None:
    for t in TABLES:
        op.add_column(t, sa.Column("plan_keys", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("users", sa.Column("plan_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_users_plan_id", "users", "plans", ["plan_id"], ["id"], ondelete="SET NULL")
    # Existing Stripe subscribers keep the plan they pay for; everyone else keeps full access (plan_id NULL).
    op.execute("""
        UPDATE users SET plan_id = s.plan_id FROM (
            SELECT DISTINCT ON (user_id) user_id, plan_id FROM subscriptions
            WHERE plan_id IS NOT NULL AND stripe_subscription_id IS NOT NULL
              AND status IN ('active', 'trialing', 'past_due')
            ORDER BY user_id, created_at DESC) s
        WHERE users.id = s.user_id
    """)


def downgrade() -> None:
    op.drop_constraint("fk_users_plan_id", "users", type_="foreignkey")
    op.drop_column("users", "plan_id")
    for t in TABLES:
        op.drop_column(t, "plan_keys")
