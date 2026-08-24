"""add exit settings to instrument timeframe settings

Revision ID: a2b3c4d5e6f7
Revises: f1a2b3c4d5e6
Create Date: 2026-07-28
"""

from alembic import op
import sqlalchemy as sa


revision = "a2b3c4d5e6f7"
down_revision = "f1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("instrument_timeframe_settings", sa.Column("theta_flat_exit_minutes", sa.Float(), nullable=True))
    op.add_column("instrument_timeframe_settings", sa.Column("theta_flat_exit_max_r", sa.Float(), nullable=True))
    op.add_column(
        "instrument_timeframe_settings",
        sa.Column("universal_under_half_r_wait_minutes", sa.Integer(), nullable=True),
    )
    op.add_column("instrument_timeframe_settings", sa.Column("universal_under_half_r_min_r", sa.Float(), nullable=True))


def downgrade():
    op.drop_column("instrument_timeframe_settings", "universal_under_half_r_min_r")
    op.drop_column("instrument_timeframe_settings", "universal_under_half_r_wait_minutes")
    op.drop_column("instrument_timeframe_settings", "theta_flat_exit_max_r")
    op.drop_column("instrument_timeframe_settings", "theta_flat_exit_minutes")
