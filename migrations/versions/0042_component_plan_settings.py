"""Component plan membership by family and MP, separate from imported rows."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0042_component_plan_settings"
down_revision = "0041_component_tracking"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "operation_component_plan_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "subject_id",
            sa.Uuid(),
            sa.ForeignKey("operation_compatibility_subjects.id"),
            nullable=False,
        ),
        sa.Column("family", sa.String(200), nullable=False),
        sa.Column("maintenance_type", sa.String(20), nullable=False),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column(
            "items", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("subject_id", "family", "maintenance_type"),
        sa.CheckConstraint(
            "mode IN ('inherited', 'excluded', 'manual')", name="ck_component_plan_mode"
        ),
        sa.CheckConstraint("version > 0", name="ck_component_plan_version"),
    )
    op.create_index(
        op.f("ix_operation_component_plan_settings_updated_by"),
        "operation_component_plan_settings",
        ["updated_by"],
    )


def downgrade():
    op.drop_table("operation_component_plan_settings")
