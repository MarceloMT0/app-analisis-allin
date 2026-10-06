"""Automatic family baselines for liquid repeated-output analysis."""

import sqlalchemy as sa
from alembic import op

revision = "0014_liquidos_historicos"
down_revision = "0013_frecuencia_jsonb"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "operation_repeated_output_quota_policies",
        sa.Column("minimum_samples", sa.Integer(), nullable=False, server_default="10"),
    )
    op.alter_column(
        "operation_repeated_output_quota_policies",
        "quota_quantity",
        existing_type=sa.Numeric(18, 6),
        nullable=True,
    )
    op.drop_constraint(
        "ck_output_quota_quantity",
        "operation_repeated_output_quota_policies",
        type_="check",
    )
    op.create_check_constraint(
        "ck_output_quota_quantity",
        "operation_repeated_output_quota_policies",
        "policy_type = 'liquid' OR quota_quantity > 0",
    )
    op.execute(
        sa.text("""
        INSERT INTO recalculation_jobs
            (id, batch_id, job_type, status, trigger_entity_type,
             trigger_entity_id, requested_by)
        SELECT
            '00000000-0000-0000-0000-000000000014', id,
            'preventive_status', 'pending', 'liquid_analysis_rules',
            '0014_liquidos_historicos',
            '00000000-0000-0000-0000-000000000001'
        FROM import_batches
        WHERE status = 'published'
        ORDER BY published_at DESC NULLS LAST, started_at DESC
        LIMIT 1
        ON CONFLICT (id) DO NOTHING
        """)
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.scalar(
        sa.text("""
        SELECT count(*)
        FROM operation_repeated_output_quota_policies
        WHERE quota_quantity IS NULL
        """)
    ):
        raise RuntimeError(
            "Existen políticas automáticas de líquidos; desactívalas antes de revertir."
        )
    op.drop_constraint(
        "ck_output_quota_quantity",
        "operation_repeated_output_quota_policies",
        type_="check",
    )
    op.create_check_constraint(
        "ck_output_quota_quantity",
        "operation_repeated_output_quota_policies",
        "quota_quantity > 0",
    )
    op.alter_column(
        "operation_repeated_output_quota_policies",
        "quota_quantity",
        existing_type=sa.Numeric(18, 6),
        nullable=False,
    )
    op.drop_column("operation_repeated_output_quota_policies", "minimum_samples")
