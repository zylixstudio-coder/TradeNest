"""multi instrument runtime scope

Revision ID: f7a1c9d8e2b3
Revises: e2f1a0b3c4d5
Create Date: 2026-06-28

"""

from alembic import op
import sqlalchemy as sa


revision = "f7a1c9d8e2b3"
down_revision = "e2f1a0b3c4d5"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("daily_trading_ledgers", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("symbol", sa.String(length=40), nullable=False, server_default="NIFTY")
        )
        batch_op.drop_constraint("uq_daily_ledger_session_date", type_="unique")
        batch_op.create_unique_constraint(
            "uq_daily_ledger_symbol_session_date", ["symbol", "session_date"]
        )
        batch_op.create_index("ix_daily_trading_ledgers_symbol", ["symbol"], unique=False)

    with op.batch_alter_table("bot_runtime_state", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("symbol", sa.String(length=40), nullable=False, server_default="NIFTY")
        )
        batch_op.create_unique_constraint("uq_bot_runtime_state_symbol", ["symbol"])
        batch_op.create_index("ix_bot_runtime_state_symbol", ["symbol"], unique=False)


def downgrade():
    with op.batch_alter_table("bot_runtime_state", schema=None) as batch_op:
        batch_op.drop_index("ix_bot_runtime_state_symbol")
        batch_op.drop_constraint("uq_bot_runtime_state_symbol", type_="unique")
        batch_op.drop_column("symbol")

    with op.batch_alter_table("daily_trading_ledgers", schema=None) as batch_op:
        batch_op.drop_index("ix_daily_trading_ledgers_symbol")
        batch_op.drop_constraint("uq_daily_ledger_symbol_session_date", type_="unique")
        batch_op.create_unique_constraint("uq_daily_ledger_session_date", ["session_date"])
        batch_op.drop_column("symbol")
