"""what the website shows: sign-ins, build parts, logs and live health"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("logins",
        sa.Column("key", sa.String(), primary_key=True),
        sa.Column("github_id", sa.BigInteger(), nullable=False),
        sa.Column("login", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("logs",
        sa.Column("run_id", sa.String(), sa.ForeignKey("runs.id"), primary_key=True),
        sa.Column("job", sa.String(), primary_key=True),
        sa.Column("text", sa.String(), nullable=False))
    op.add_column("runs", sa.Column("parts", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False))
    op.add_column("services", sa.Column("phase", sa.String()))
    op.add_column("services", sa.Column("phase_message", sa.String()))
    op.add_column("services", sa.Column("phase_at", sa.DateTime(timezone=True)))


def downgrade():
    for column in ("phase", "phase_message", "phase_at"):
        op.drop_column("services", column)
    op.drop_column("runs", "parts")
    op.drop_table("logs")
    op.drop_table("logins")
