"""kite credentials table

Revision ID: b2c3d4e5f6a7
Revises: f0a1b2c3d4e6
Create Date: 2026-07-07
"""

from alembic import op
import sqlalchemy as sa


revision = "b2c3d4e5f6a7"
down_revision = "f0a1b2c3d4e6"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "kite_credentials",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("access_token", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade():
    op.drop_table("kite_credentials")
