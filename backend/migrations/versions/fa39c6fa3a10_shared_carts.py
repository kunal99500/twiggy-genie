"""Add expiring shared cart invitations."""

from alembic import op
import sqlalchemy as sa


revision = "fa39c6fa3a10"
down_revision = "816a83456dde"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "group_orders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("twiggy.users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        schema="twiggy",
    )
    op.create_index("ix_twiggy_group_orders_owner_id", "group_orders", ["owner_id"], schema="twiggy")


def downgrade():
    op.drop_table("group_orders", schema="twiggy")
