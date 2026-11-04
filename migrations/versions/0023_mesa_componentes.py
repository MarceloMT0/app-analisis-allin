"""Stable component workspace: keywords, dismissals and current frequency hierarchy."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0023_mesa_componentes"
down_revision = "0022_palabras_clave_variantes"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "operation_component_workspace",
        sa.Column(
            "subject_id",
            sa.Uuid(),
            sa.ForeignKey("operation_compatibility_subjects.id"),
            primary_key=True,
        ),
        sa.Column("keywords", JSONB(), nullable=False),
        sa.Column("dismissed_codes", JSONB(), nullable=False),
        sa.Column("default_alternatives", JSONB(), nullable=False),
        sa.Column("consumption_policy", JSONB()),
        sa.Column("default_frequency_km", sa.Numeric(14, 3)),
        sa.Column("variant_frequencies", JSONB(), nullable=False),
        sa.Column("code_frequencies", JSONB(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("version > 0", name="ck_component_workspace_version"),
        sa.CheckConstraint(
            "default_frequency_km IS NULL OR default_frequency_km > 0",
            name="ck_component_workspace_frequency",
        ),
    )
    op.create_index("ix_component_workspace_actor", "operation_component_workspace", ["updated_by"])


def downgrade():
    op.drop_table("operation_component_workspace")
