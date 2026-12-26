"""Account recovery, remembered browsers and delivery addresses."""

from alembic import op
import sqlalchemy as sa


revision = "c1480d527a21"
down_revision = "fa39c6fa3a10"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("auth_version", sa.Integer(), server_default="0", nullable=False), schema="twiggy")
    op.add_column("users", sa.Column("recovery_hash", sa.String(64)), schema="twiggy")
    op.add_column("users", sa.Column("reset_hash", sa.String(64)), schema="twiggy")
    op.add_column("users", sa.Column("reset_expires", sa.DateTime(timezone=True)), schema="twiggy")
    op.create_table(
        "browser_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("twiggy.users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("secret_hash", sa.String(64), unique=True, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        schema="twiggy",
    )
    op.create_table(
        "saved_addresses",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("twiggy.users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("label", sa.String(40), nullable=False),
        sa.Column("city", sa.String(), nullable=False),
        sa.Column("address", sa.String(), nullable=False),
        sa.Column("latitude", sa.Float()),
        sa.Column("longitude", sa.Float()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        schema="twiggy",
    )
    for table in ("browser_sessions", "saved_addresses"):
        op.create_index(f"ix_twiggy_{table}_user_id", table, ["user_id"], schema="twiggy")


def downgrade():
    op.drop_table("saved_addresses", schema="twiggy")
    op.drop_table("browser_sessions", schema="twiggy")
    for column in ("reset_expires", "reset_hash", "recovery_hash", "auth_version"):
        op.drop_column("users", column, schema="twiggy")
