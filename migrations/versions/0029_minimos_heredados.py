"""General and variant minimums; existing exact-code corrections stay authoritative."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0029_minimos_heredados"
down_revision = "0028_cantidad_minima_cambio"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "operation_component_minimum_settings",
        sa.Column(
            "subject_id",
            sa.Uuid(),
            sa.ForeignKey("operation_compatibility_subjects.id"),
            primary_key=True,
        ),
        sa.Column("default_quantity", sa.Numeric(18, 6)),
        sa.Column("variant_quantities", JSONB(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "default_quantity IS NULL OR (default_quantity > 0 AND default_quantity <= 1000000)",
            name="ck_component_minimum_default",
        ),
        sa.CheckConstraint("version > 0", name="ck_component_minimum_settings_version"),
    )
    op.create_index(
        "ix_operation_component_minimum_settings_updated_by",
        "operation_component_minimum_settings",
        ["updated_by"],
    )


def downgrade():
    op.drop_table("operation_component_minimum_settings")
