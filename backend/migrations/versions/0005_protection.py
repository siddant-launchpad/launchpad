"""what the healer says about each service"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("services", sa.Column("protection", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False))


def downgrade():
    op.drop_column("services", "protection")
