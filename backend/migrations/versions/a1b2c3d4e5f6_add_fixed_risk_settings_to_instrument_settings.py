"""add fixed risk settings to instrument timeframe settings

Revision ID: a1b2c3d4e5f6
Revises: c1d2e3f4a5b6
Create Date: 2026-06-29
"""

from alembic import op
import sqlalchemy as sa


revision = "a1b2c3d4e5f6"
down_revision = "c1d2e3f4a5b6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "instrument_timeframe_settings",
        sa.Column("use_fixed_stop_loss", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "instrument_timeframe_settings",
        sa.Column("fixed_stop_loss_pct", sa.Float(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "instrument_timeframe_settings",
        sa.Column("use_fixed_target_price", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "instrument_timeframe_settings",
        sa.Column("fixed_target_price_pct", sa.Float(), nullable=False, server_default=sa.text("0")),
    )


def downgrade():
    op.drop_column("instrument_timeframe_settings", "fixed_target_price_pct")
    op.drop_column("instrument_timeframe_settings", "use_fixed_target_price")
    op.drop_column("instrument_timeframe_settings", "fixed_stop_loss_pct")
    op.drop_column("instrument_timeframe_settings", "use_fixed_stop_loss")
