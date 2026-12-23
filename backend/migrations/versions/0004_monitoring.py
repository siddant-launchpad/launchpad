"""dependencies and alerts"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("services", sa.Column("depends_on", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False))
    op.add_column("services", sa.Column("alerts", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=True))


def downgrade():
    op.drop_column("services", "alerts")
    op.drop_column("services", "depends_on")
