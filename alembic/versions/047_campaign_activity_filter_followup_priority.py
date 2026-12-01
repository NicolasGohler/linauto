"""Activity filter and follow-up priority on campaigns.

campaigns.filter_max_inactive_days INTEGER NULL — skip leads whose newest
visible post/comment is older than N days (or who show none). NULL = off.
campaigns.followup_priority INTEGER NOT NULL DEFAULT 0 — higher is served
first when campaigns share the account's daily message cap.

Revision ID: 047_campaign_activity_filter
Revises: 046_campaign_connections_paused
Create Date: 2026-12-01
"""
from alembic import op
import sqlalchemy as sa

revision = "047_campaign_activity_filter"
down_revision = "046_campaign_connections_paused"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("campaigns", sa.Column("filter_max_inactive_days", sa.Integer(), nullable=True))
    op.add_column(
        "campaigns",
        sa.Column("followup_priority", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("campaigns", "followup_priority")
    op.drop_column("campaigns", "filter_max_inactive_days")
