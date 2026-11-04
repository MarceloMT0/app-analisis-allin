"""Shared immutable policy evidence, retaining every existing result."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0027_evidencia_compatibilidad"
down_revision = "0026_calculos_reutilizables"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "compatibility_policy_snapshots",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "calculation_run_id", sa.Uuid(), sa.ForeignKey("calculation_runs.id"), nullable=False
        ),
        sa.Column("code", sa.String(200), nullable=False),
        sa.Column("payload", JSONB(), nullable=False),
    )
    op.create_index(
        "ix_compatibility_policy_snapshots_calculation_run_id",
        "compatibility_policy_snapshots",
        ["calculation_run_id"],
    )
    op.add_column(
        "derived_component_compatibility",
        sa.Column(
            "policy_snapshot_id", sa.Uuid(), sa.ForeignKey("compatibility_policy_snapshots.id")
        ),
    )
    op.create_index(
        "ix_compatibility_policy_snapshot",
        "derived_component_compatibility",
        ["policy_snapshot_id"],
    )


def downgrade():
    op.drop_index("ix_compatibility_policy_snapshot", table_name="derived_component_compatibility")
    op.drop_column("derived_component_compatibility", "policy_snapshot_id")
    op.drop_table("compatibility_policy_snapshots")
