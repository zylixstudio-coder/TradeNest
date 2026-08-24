"""instrument timeframe settings

Revision ID: c1d2e3f4a5b6
Revises: f7a1c9d8e2b3
Create Date: 2026-06-28

"""

from alembic import op
import sqlalchemy as sa


revision = "c1d2e3f4a5b6"
down_revision = "f7a1c9d8e2b3"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "instrument_timeframe_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("use_4h_macro", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("use_2h_macro", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("use_1h_macro", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("use_1d_macro", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("use_4h", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("use_2h", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("use_1h", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("use_15m", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("use_10m", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("use_1m", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("base_atr_timeframe", sa.String(length=4), nullable=False, server_default=sa.text("'5m'")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("symbol", name="uq_instrument_timeframe_settings_symbol"),
    )
    op.create_index(
        op.f("ix_instrument_timeframe_settings_symbol"),
        "instrument_timeframe_settings",
        ["symbol"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        op.f("ix_instrument_timeframe_settings_symbol"),
        table_name="instrument_timeframe_settings",
    )
    op.drop_table("instrument_timeframe_settings")
