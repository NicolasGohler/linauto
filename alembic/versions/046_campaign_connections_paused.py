""""Pause invites only" flag on campaigns.

campaigns.connections_paused BOOLEAN NOT NULL DEFAULT 0 — when set, the campaign
stays ACTIVE (acceptances and follow-ups continue) but sends no new connection
requests.

Revision ID: 046_campaign_connections_paused
Revises: 045_campaign_send_window
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa

revision = "046_campaign_connections_paused"
down_revision = "045_campaign_send_window"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "campaigns",
        sa.Column("connections_paused", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("campaigns", "connections_paused")
