"""Add net day pnl to positions.

Revision ID: f1a2b3c4d5e6
Revises: e9f4a1b2c3d4
Create Date: 2026-07-14 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "f1a2b3c4d5e6"
down_revision = "e9f4a1b2c3d4"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("positions", sa.Column("net_day_pnl_inr", sa.Float(), nullable=True))


def downgrade():
    op.drop_column("positions", "net_day_pnl_inr")
