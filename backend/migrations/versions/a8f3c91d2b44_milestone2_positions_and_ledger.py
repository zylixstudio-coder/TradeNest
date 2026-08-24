"""milestone2 positions and daily ledger

Revision ID: a8f3c91d2b44
Revises: e613d29b1ef3
Create Date: 2026-05-06

"""
from alembic import op
import sqlalchemy as sa


revision = "a8f3c91d2b44"
down_revision = "e613d29b1ef3"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "daily_trading_ledgers",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("trades_opened_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("realized_pnl_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("starting_equity_inr", sa.Float(), nullable=True),
        sa.Column("consecutive_red_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_exposure_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_date", name="uq_daily_ledger_session_date"),
    )
    op.create_index("ix_daily_trading_ledgers_session_date", "daily_trading_ledgers", ["session_date"])

    op.create_table(
        "positions",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("side", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("tier_at_entry", sa.String(length=20), nullable=False),
        sa.Column("entry_time_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("entry_underlying_price", sa.Float(), nullable=False),
        sa.Column("quantity_lots", sa.Integer(), nullable=False),
        sa.Column("initial_stop_price", sa.Float(), nullable=False),
        sa.Column("current_stop_price", sa.Float(), nullable=False),
        sa.Column("target_price", sa.Float(), nullable=False),
        sa.Column("risk_per_unit", sa.Float(), nullable=False),
        sa.Column("option_tradingsymbol", sa.String(length=64), nullable=True),
        sa.Column("option_exchange", sa.String(length=12), nullable=False, server_default="NFO"),
        sa.Column("kite_order_id", sa.String(length=40), nullable=True),
        sa.Column("trailing_armed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("extreme_price_since_entry", sa.Float(), nullable=True),
        sa.Column("exit_reason", sa.String(length=80), nullable=True),
        sa.Column("closed_at_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("realized_pnl_inr", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_positions_symbol_status", "positions", ["symbol", "status"])
    op.create_index("ix_positions_status", "positions", ["status"])


def downgrade():
    op.drop_index("ix_positions_status", table_name="positions")
    op.drop_index("ix_positions_symbol_status", table_name="positions")
    op.drop_table("positions")
    op.drop_index("ix_daily_trading_ledgers_session_date", table_name="daily_trading_ledgers")
    op.drop_table("daily_trading_ledgers")
