"""Bot runtime peak equity for drawdown lot rules

Revision ID: c8e4d21b90aa
Revises: b4c2e91a8f01
Create Date: 2026-05-06

"""

from alembic import op
import sqlalchemy as sa


revision = "c8e4d21b90aa"
down_revision = "b4c2e91a8f01"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "bot_runtime_state",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("peak_equity_inr", sa.Float(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute("INSERT INTO bot_runtime_state (id, peak_equity_inr) VALUES (1, 0)")


def downgrade():
    op.drop_table("bot_runtime_state")
