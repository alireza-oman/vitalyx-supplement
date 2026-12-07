from alembic import op
import sqlalchemy as sa


revision = "797a9c869883"
down_revision = "c328e2cd01d5"
branch_labels = None
depends_on = None

naming_convention = {
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
}


def _drop_fk(batch_op, inspector, table_name, column_name, referred_table):
    for fk in inspector.get_foreign_keys(table_name):
        if fk["constrained_columns"] == [column_name]:
            fk_name = fk["name"] or f"fk_{table_name}_{column_name}_{referred_table}"
            batch_op.drop_constraint(fk_name, type_="foreignkey")
            break


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    with op.batch_alter_table("carts", schema=None, naming_convention=naming_convention) as batch_op:
        _drop_fk(batch_op, inspector, "carts", "user_id", "user")
        batch_op.create_foreign_key(
            "fk_carts_user_id_user",
            "user",
            ["user_id"],
            ["id"],
            ondelete="CASCADE",
        )

    with op.batch_alter_table("order_items", schema=None, naming_convention=naming_convention) as batch_op:
        _drop_fk(batch_op, inspector, "order_items", "order_id", "orders")
        _drop_fk(batch_op, inspector, "order_items", "product_id", "products")
        batch_op.create_foreign_key(
            "fk_order_items_order_id_orders",
            "orders",
            ["order_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_foreign_key(
            "fk_order_items_product_id_products",
            "products",
            ["product_id"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("payments", schema=None, naming_convention=naming_convention) as batch_op:
        _drop_fk(batch_op, inspector, "payments", "order_id", "orders")
        batch_op.create_foreign_key(
            "fk_payments_order_id_orders",
            "orders",
            ["order_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_index(
            batch_op.f("ix_payments_tracking_number"),
            ["tracking_number"],
            unique=False,
        )


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    with op.batch_alter_table("payments", schema=None, naming_convention=naming_convention) as batch_op:
        batch_op.drop_index(batch_op.f("ix_payments_tracking_number"))
        _drop_fk(batch_op, inspector, "payments", "order_id", "orders")
        batch_op.create_foreign_key(
            "fk_payments_order_id_orders",
            "orders",
            ["order_id"],
            ["id"],
        )

    with op.batch_alter_table("order_items", schema=None, naming_convention=naming_convention) as batch_op:
        _drop_fk(batch_op, inspector, "order_items", "product_id", "products")
        _drop_fk(batch_op, inspector, "order_items", "order_id", "orders")
        batch_op.create_foreign_key(
            "fk_order_items_product_id_products",
            "products",
            ["product_id"],
            ["id"],
        )
        batch_op.create_foreign_key(
            "fk_order_items_order_id_orders",
            "orders",
            ["order_id"],
            ["id"],
        )

    with op.batch_alter_table("carts", schema=None, naming_convention=naming_convention) as batch_op:
        _drop_fk(batch_op, inspector, "carts", "user_id", "user")
        batch_op.create_foreign_key(
            "fk_carts_user_id_user",
            "user",
            ["user_id"],
            ["id"],
        )