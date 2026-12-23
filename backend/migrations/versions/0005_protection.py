"""what the healer says about each service, and other apps in the cluster"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("services", sa.Column("protection", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False))
    op.create_table(
        "apps",
        sa.Column("namespace", sa.String(), nullable=False), sa.Column("name", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("checks", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("protection", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False), sa.Column("wanted", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("namespace", "name"))


def downgrade():
    op.drop_table("apps")
    op.drop_column("services", "protection")
