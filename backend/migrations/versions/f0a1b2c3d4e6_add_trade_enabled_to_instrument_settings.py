"""add trade_enabled to instrument timeframe settings

Revision ID: f0a1b2c3d4e6
Revises: e1f2a3b4c5d6
Create Date: 2026-06-29
"""

from alembic import op
import sqlalchemy as sa


revision = "f0a1b2c3d4e6"
down_revision = "e1f2a3b4c5d6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "instrument_timeframe_settings",
        sa.Column("trade_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.execute("UPDATE instrument_timeframe_settings SET trade_enabled = true WHERE trade_enabled IS NULL")


def downgrade():
    op.drop_column("instrument_timeframe_settings", "trade_enabled")
