"""Version 1 §8 — persist R-multiple on close; compound bonus state on bot_runtime_state

Revision ID: d1a0c3f4e5b6
Revises: c8e4d21b90aa
Create Date: 2026-05-13

"""

from alembic import op
import sqlalchemy as sa


revision = "d1a0c3f4e5b6"
down_revision = "c8e4d21b90aa"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("positions", sa.Column("r_multiple", sa.Float(), nullable=True))
    op.add_column(
        "bot_runtime_state",
        sa.Column("v1_compound_extra_lots", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "bot_runtime_state",
        sa.Column("v1_compound_anchor_equity_inr", sa.Float(), nullable=True),
    )


def downgrade():
    op.drop_column("bot_runtime_state", "v1_compound_anchor_equity_inr")
    op.drop_column("bot_runtime_state", "v1_compound_extra_lots")
    op.drop_column("positions", "r_multiple")
