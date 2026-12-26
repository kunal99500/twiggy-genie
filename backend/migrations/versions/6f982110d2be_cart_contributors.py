"""Keep shared-cart contributions separate by guest."""

from alembic import op
import sqlalchemy as sa


revision = "6f982110d2be"
down_revision = "c1480d527a21"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "cart_items", sa.Column("guest_id", sa.Uuid(), nullable=True), schema="twiggy"
    )
    op.create_foreign_key(
        "fk_cart_items_guest", "cart_items", "users", ["guest_id"], ["id"],
        source_schema="twiggy", referent_schema="twiggy", ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint("fk_cart_items_guest", "cart_items", schema="twiggy", type_="foreignkey")
    op.drop_column("cart_items", "guest_id", schema="twiggy")
