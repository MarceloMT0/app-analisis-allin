"""Versioned worker publications for technical profiles and compatibility."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0019_compatibilidad_publicada"
down_revision = "0018_ficha_tecnica"
branch_labels = None
depends_on = None


def _columns():
    return [
        sa.Column(
            "calculation_run_id",
            sa.Uuid(),
            sa.ForeignKey("calculation_runs.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("padron", sa.String(50), primary_key=True),
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("import_batches.id"), nullable=False),
        sa.Column("payload", JSONB(), nullable=False),
    ]


def upgrade():
    op.create_table("derived_technical_profiles", *_columns())
    op.create_index("ix_technical_profile_batch", "derived_technical_profiles", ["batch_id"])
    op.create_table(
        "derived_component_compatibility",
        *_columns(),
        sa.Column("code", sa.String(200), primary_key=True),
        sa.Column(
            "subject_id",
            sa.Uuid(),
            sa.ForeignKey("operation_compatibility_subjects.id"),
            nullable=False,
        ),
        sa.Column("component", sa.String(300), nullable=False),
        sa.Column("system", sa.String(300), nullable=False),
        sa.Column("state", sa.String(30), nullable=False),
    )
    op.create_index("ix_compatibility_batch", "derived_component_compatibility", ["batch_id"])
    op.create_index("ix_compatibility_subject", "derived_component_compatibility", ["subject_id"])
    op.create_index(
        "ix_compatibility_scope",
        "derived_component_compatibility",
        ["calculation_run_id", "component", "code", "state"],
    )


def downgrade():
    op.drop_table("derived_component_compatibility")
    op.drop_table("derived_technical_profiles")
