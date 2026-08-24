"""resync runtime state sequence

Revision ID: e1f2a3b4c5d6
Revises: d4e5f6a7b8c9
Create Date: 2026-06-28

"""

from alembic import op


revision = "e1f2a3b4c5d6"
down_revision = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        """
        SELECT setval(
            pg_get_serial_sequence('bot_runtime_state', 'id'),
            GREATEST(COALESCE((SELECT MAX(id) FROM bot_runtime_state), 1), 1),
            true
        )
        """
    )
    op.execute(
        """
        SELECT setval(
            pg_get_serial_sequence('daily_trading_ledgers', 'id'),
            GREATEST(COALESCE((SELECT MAX(id) FROM daily_trading_ledgers), 1), 1),
            true
        )
        """
    )


def downgrade():
    pass
