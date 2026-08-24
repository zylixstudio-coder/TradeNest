"""add entry_tk_bias to positions

Revision ID: e9f4a1b2c3d4
Revises: b2c3d4e5f6a7
Create Date: 2026-07-07

"""

from alembic import op
import sqlalchemy as sa


revision = "e9f4a1b2c3d4"
down_revision = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "ALTER TABLE positions ADD COLUMN IF NOT EXISTS entry_tk_bias VARCHAR(8)"
    )


def downgrade():
    op.drop_column("positions", "entry_tk_bias")
