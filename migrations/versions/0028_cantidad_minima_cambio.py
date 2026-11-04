"""Operational minimum change quantities by exact ERP code."""

import sqlalchemy as sa
from alembic import op

revision = "0028_cantidad_minima_cambio"
down_revision = "0027_evidencia_compatibilidad"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "operation_component_minimum_quantities",
        sa.Column("code", sa.String(200), primary_key=True),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(2000), nullable=False),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "quantity > 0 AND quantity <= 1000000", name="ck_component_minimum_quantity"
        ),
        sa.CheckConstraint("version > 0", name="ck_component_minimum_version"),
    )
    op.create_index(
        "ix_operation_component_minimum_quantities_updated_by",
        "operation_component_minimum_quantities",
        ["updated_by"],
    )


def downgrade():
    op.drop_table("operation_component_minimum_quantities")
