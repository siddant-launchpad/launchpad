"""temporary copies of pull requests"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "previews",
        sa.Column("service_id", sa.Integer(), sa.ForeignKey("services.id"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=False), sa.Column("author", sa.String(), nullable=False),
        sa.Column("commit", sa.String(), nullable=False), sa.Column("digest", sa.String(), nullable=True),
        sa.Column("state", sa.String(), nullable=False), sa.Column("message", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("ready_at", sa.DateTime(timezone=True), nullable=True), sa.Column("ended", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("service_id", "number"))


def downgrade():
    op.drop_table("previews")
