"""plans editable in the admin panel: card fields (tagline, button label, contact email, "Most popular"), filled once
from content/site_content.json so the pricing pages look the same after the upgrade

Revision ID: d2f9b4a7c613
Revises: c8a4e6d2f157
Create Date: 2026-12-16 16:00:00.000000
"""
import json
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd2f9b4a7c613'
down_revision: Union[str, None] = 'c8a4e6d2f157'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CONTENT = Path(__file__).resolve().parents[2] / "content" / "site_content.json"


def upgrade() -> None:
    op.add_column('plans', sa.Column('tagline', sa.String(length=200), server_default='', nullable=False))
    op.add_column('plans', sa.Column('cta_label', sa.String(length=60), server_default='', nullable=False))
    op.add_column('plans', sa.Column('contact_email', sa.String(length=200), server_default='', nullable=False))
    op.add_column('plans', sa.Column('highlight', sa.Boolean(), server_default=sa.false(), nullable=False))

    content = json.loads(CONTENT.read_text(encoding="utf-8")) if CONTENT.exists() else {}
    # Saved site content (site_content rows) wins over the file, as in routers/public.get_content.
    site = sa.table('site_content', sa.column('key', sa.String), sa.column('value', sa.JSON))
    for key, value in op.get_bind().execute(sa.select(site.c.key, site.c.value)).all():
        if isinstance(value, dict):
            content[key] = value
    plans = sa.table('plans', sa.column('key', sa.String), sa.column('name', sa.String), sa.column('tagline', sa.String),
                     sa.column('cta_label', sa.String), sa.column('contact_email', sa.String),
                     sa.column('features', sa.JSON), sa.column('description', sa.Text), sa.column('highlight', sa.Boolean))
    conn = op.get_bind()
    for row in conn.execute(sa.select(plans.c.key, plans.c.features, plans.c.description)).all():
        c = content.get(row.key) or {}
        values = {"tagline": (c.get("tagline") or "")[:200], "cta_label": (c.get("cta") or "")[:60],
                  "contact_email": (c.get("contact_email") or "")[:200], "highlight": row.key == "self-study"}
        if not row.features and c.get("included"):
            values["features"] = c["included"]
        if not row.description and c.get("description"):
            values["description"] = c["description"]
        if c.get("title"):
            values["name"] = c["title"][:100]
        conn.execute(plans.update().where(plans.c.key == row.key).values(**values))


def downgrade() -> None:
    for col in ('highlight', 'contact_email', 'cta_label', 'tagline'):
        op.drop_column('plans', col)
