"""Operational code availability, independent from classification and history."""

import sqlalchemy as sa
from alembic import op

revision = "0021_estado_codigos"
down_revision = "0020_variantes_componentes"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "operation_component_code_states",
        sa.Column("code", sa.String(200), primary_key=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(2000), nullable=False),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("version > 0", name="ck_component_code_state_version"),
    )
    op.create_index(
        "ix_component_code_state_actor", "operation_component_code_states", ["updated_by"]
    )


def downgrade():
    op.drop_table("operation_component_code_states")
