"""Version 1 §7 loss tally + optional fill prices for reconcile

Revision ID: b4c2e91a8f01
Revises: a8f3c91d2b44
Create Date: 2026-05-06

"""

from alembic import op
import sqlalchemy as sa


revision = "b4c2e91a8f01"
down_revision = "a8f3c91d2b44"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "daily_trading_ledgers",
        sa.Column("loss_trades_today", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("positions", sa.Column("avg_entry_price_inr", sa.Float(), nullable=True))
    op.add_column("positions", sa.Column("avg_exit_price_inr", sa.Float(), nullable=True))


def downgrade():
    op.drop_column("positions", "avg_exit_price_inr")
    op.drop_column("positions", "avg_entry_price_inr")
    op.drop_column("daily_trading_ledgers", "loss_trades_today")
