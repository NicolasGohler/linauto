"""Optional per-campaign send window.

campaigns.send_timezone   VARCHAR(64) — IANA zone for the window (e.g. Europe/Paris)
campaigns.send_start_hour INTEGER     — local hour the window opens
campaigns.send_end_hour   INTEGER     — local hour the window closes
All NULL = the campaign follows the account's work window (legacy behaviour).

Revision ID: 045_campaign_send_window
Revises: 044_add_x_enrichment
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa

revision = "045_campaign_send_window"
down_revision = "044_add_x_enrichment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("campaigns", sa.Column("send_timezone", sa.String(64), nullable=True))
    op.add_column("campaigns", sa.Column("send_start_hour", sa.Integer(), nullable=True))
    op.add_column("campaigns", sa.Column("send_end_hour", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("campaigns", "send_end_hour")
    op.drop_column("campaigns", "send_start_hour")
    op.drop_column("campaigns", "send_timezone")
