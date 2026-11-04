"""Explicit targets, coalesced triggers and immutable phase products."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0026_calculos_reutilizables"
down_revision = "0025_consultas_publicadas"
branch_labels = depends_on = None


def upgrade():
    op.add_column(
        "query_erp_codes", sa.Column("descriptions", JSONB(), nullable=False, server_default="[]")
    )
    for column in (
        sa.Column("coalesce_key", sa.String(200)),
        sa.Column("target_mode", sa.String(20), nullable=False, server_default="live"),
        sa.Column("requested_batch_id", sa.Uuid(), sa.ForeignKey("import_batches.id")),
        sa.Column("effective_batch_id", sa.Uuid(), sa.ForeignKey("import_batches.id")),
        sa.Column("not_before", sa.DateTime(timezone=True)),
        sa.Column("last_requested_at", sa.DateTime(timezone=True)),
        sa.Column("calculation_run_id", sa.Uuid(), sa.ForeignKey("calculation_runs.id")),
    ):
        op.add_column("recalculation_jobs", column)
    op.create_index(
        "uq_recalculation_pending_key",
        "recalculation_jobs",
        ["coalesce_key"],
        unique=True,
        postgresql_where=sa.text("status = 'pending' AND coalesce_key IS NOT NULL"),
    )
    op.create_table(
        "calculation_input_snapshots",
        sa.Column(
            "calculation_run_id", sa.Uuid(), sa.ForeignKey("calculation_runs.id"), primary_key=True
        ),
        sa.Column("signature", sa.String(64), nullable=False),
        sa.Column("payload", JSONB(), nullable=False),
    )
    op.create_table(
        "calculation_phase_artifacts",
        sa.Column("signature", sa.String(64), primary_key=True),
        sa.Column("phase", sa.String(60), nullable=False),
        sa.Column("source_run_id", sa.Uuid(), sa.ForeignKey("calculation_runs.id"), nullable=False),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
    )
    op.create_index(
        "ix_calculation_phase_artifacts_source_run_id",
        "calculation_phase_artifacts",
        ["source_run_id"],
    )
    op.create_table(
        "calculation_product_references",
        sa.Column(
            "calculation_run_id", sa.Uuid(), sa.ForeignKey("calculation_runs.id"), primary_key=True
        ),
        sa.Column("product", sa.String(60), primary_key=True),
        sa.Column("source_run_id", sa.Uuid(), sa.ForeignKey("calculation_runs.id"), nullable=False),
        sa.Column("signature", sa.String(64), nullable=False),
    )
    op.create_index(
        "ix_calculation_product_references_source_run_id",
        "calculation_product_references",
        ["source_run_id"],
    )
    op.create_table(
        "recalculation_triggers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("recalculation_jobs.id"), nullable=False),
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("import_batches.id"), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column("entity_type", sa.String(100), nullable=False),
        sa.Column("entity_id", sa.String(200), nullable=False),
        sa.Column(
            "requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_recalculation_triggers_job_id", "recalculation_triggers", ["job_id"])
    op.create_index("ix_recalculation_triggers_actor_id", "recalculation_triggers", ["actor_id"])


def downgrade():
    for table in (
        "recalculation_triggers",
        "calculation_product_references",
        "calculation_phase_artifacts",
        "calculation_input_snapshots",
    ):
        op.drop_table(table)
    op.drop_index("uq_recalculation_pending_key", table_name="recalculation_jobs")
    for column in (
        "calculation_run_id",
        "last_requested_at",
        "not_before",
        "effective_batch_id",
        "requested_batch_id",
        "target_mode",
        "coalesce_key",
    ):
        op.drop_column("recalculation_jobs", column)
    op.drop_column("query_erp_codes", "descriptions")
