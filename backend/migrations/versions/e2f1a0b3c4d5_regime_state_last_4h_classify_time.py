"""RegimeState: last 4h bar used for full regime classification (strict §3 guard)

Revision ID: e2f1a0b3c4d5
Revises: d1a0c3f4e5b6
Create Date: 2026-05-13

"""

from alembic import op
import sqlalchemy as sa


revision = "e2f1a0b3c4d5"
down_revision = "d1a0c3f4e5b6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "regime_states",
        sa.Column("last_regime_classification_4h_open_time", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    op.drop_column("regime_states", "last_regime_classification_4h_open_time")
