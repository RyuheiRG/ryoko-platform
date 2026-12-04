"""Track the site that produced each webhook event.

Revision ID: 0002_site
Revises: 0001_initial
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_site"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("webhook_events", sa.Column("site", sa.String(length=60), nullable=True))
    op.create_index("ix_webhook_events_site", "webhook_events", ["site"])


def downgrade() -> None:
    op.drop_index("ix_webhook_events_site", table_name="webhook_events")
    op.drop_column("webhook_events", "site")
