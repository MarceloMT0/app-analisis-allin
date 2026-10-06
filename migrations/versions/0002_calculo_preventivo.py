"""Agrega resultados preventivos versionados y alertas persistentes.

Revision ID: 0002_calculo_preventivo
Revises: 0001_piloto_preventivos
Create Date: 2026-09-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_calculo_preventivo"
down_revision: str | None = "0001_piloto_preventivos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    connection = op.get_bind()
    existing_alerts = connection.scalar(sa.text("SELECT count(*) FROM derived_alerts"))
    existing_actions = connection.scalar(sa.text("SELECT count(*) FROM operation_alert_actions"))
    if existing_alerts or existing_actions:
        raise RuntimeError(
            "La migracion inicial de alertas requiere tablas vacias; "
            "conserva y migra esos datos antes."
        )

    op.drop_index(
        "ix_operation_alert_actions_alert_date",
        table_name="operation_alert_actions",
    )
    op.drop_table("operation_alert_actions")
    op.drop_index("ix_derived_alerts_batch_padron", table_name="derived_alerts")
    op.drop_table("derived_alerts")

    op.create_table(
        "calculation_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("calculation_type", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("rules_version", sa.String(length=100), nullable=False),
        sa.Column("operations_cutoff_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("row_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('calculating', 'published', 'failed')",
            name="ck_calculation_runs_status",
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_calculation_runs_batch_type",
        "calculation_runs",
        ["batch_id", "calculation_type"],
    )

    op.create_table(
        "derived_preventive_status",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("calculation_run_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("padron", sa.String(length=50), nullable=False),
        sa.Column("family", sa.String(length=200), nullable=False),
        sa.Column("operational_status", sa.String(length=100), nullable=False),
        sa.Column("current_odometer_km", sa.Numeric(precision=16, scale=3), nullable=False),
        sa.Column("last_odometer_date", sa.Date(), nullable=True),
        sa.Column("last_maintenance_type", sa.String(length=100), nullable=False),
        sa.Column("last_maintenance_date", sa.Date(), nullable=True),
        sa.Column("last_work_order", sa.String(length=100), nullable=True),
        sa.Column("last_maintenance_source", sa.String(length=30), nullable=True),
        sa.Column(
            "last_maintenance_odometer_km",
            sa.Numeric(precision=16, scale=3),
            nullable=True,
        ),
        sa.Column("odometer_anchor_date", sa.Date(), nullable=True),
        sa.Column("odometer_anchor_source", sa.String(length=100), nullable=True),
        sa.Column("next_maintenance_type", sa.String(length=100), nullable=False),
        sa.Column("interval_km", sa.Numeric(precision=16, scale=3), nullable=True),
        sa.Column("target_odometer_km", sa.Numeric(precision=16, scale=3), nullable=True),
        sa.Column("remaining_km", sa.Numeric(precision=16, scale=3), nullable=True),
        sa.Column("base_state", sa.String(length=100), nullable=False),
        sa.Column("display_state", sa.String(length=100), nullable=False),
        sa.Column("crossing_date", sa.Date(), nullable=True),
        sa.Column("issues", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"]),
        sa.ForeignKeyConstraint(
            ["calculation_run_id"],
            ["calculation_runs.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("calculation_run_id", "padron"),
    )
    op.create_index(
        "ix_derived_preventive_status_batch_padron",
        "derived_preventive_status",
        ["batch_id", "padron"],
    )
    op.create_index(
        "ix_derived_preventive_status_run_state",
        "derived_preventive_status",
        ["calculation_run_id", "display_state"],
    )

    op.create_table(
        "alert_cases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("padron", sa.String(length=50), nullable=False),
        sa.Column("alert_code", sa.String(length=100), nullable=False),
        sa.Column("source_key", sa.String(length=300), nullable=False),
        sa.Column(
            "first_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_key"),
    )
    op.create_index("ix_alert_cases_padron", "alert_cases", ["padron"])

    op.create_table(
        "derived_alert_occurrences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("calculation_run_id", sa.Uuid(), nullable=False),
        sa.Column("alert_case_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("severity", sa.String(length=30), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["alert_case_id"],
            ["alert_cases.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["calculation_run_id"],
            ["calculation_runs.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("calculation_run_id", "alert_case_id"),
    )
    op.create_index(
        "ix_alert_occurrences_run",
        "derived_alert_occurrences",
        ["calculation_run_id"],
    )

    op.create_table(
        "operation_alert_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_case_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("dismissal_reason", sa.Text(), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'reviewed', 'in_progress', 'resolved', 'dismissed')",
            name="ck_operation_alert_action_status",
        ),
        sa.CheckConstraint(
            "status <> 'dismissed' OR dismissal_reason IS NOT NULL",
            name="ck_operation_alert_dismissal_reason",
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["actors.id"]),
        sa.ForeignKeyConstraint(
            ["alert_case_id"],
            ["alert_cases.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_operation_alert_actions_alert_date",
        "operation_alert_actions",
        ["alert_case_id", "occurred_at"],
    )

    op.create_table(
        "recalculation_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("job_type", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("trigger_entity_type", sa.String(length=100), nullable=True),
        sa.Column("trigger_entity_id", sa.String(length=100), nullable=True),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')",
            name="ck_recalculation_jobs_status",
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"]),
        sa.ForeignKeyConstraint(["requested_by"], ["actors.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_recalculation_jobs_status_requested",
        "recalculation_jobs",
        ["status", "requested_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_recalculation_jobs_status_requested", table_name="recalculation_jobs")
    op.drop_table("recalculation_jobs")
    op.drop_index(
        "ix_operation_alert_actions_alert_date",
        table_name="operation_alert_actions",
    )
    op.drop_table("operation_alert_actions")
    op.drop_index("ix_alert_occurrences_run", table_name="derived_alert_occurrences")
    op.drop_table("derived_alert_occurrences")
    op.drop_index("ix_alert_cases_padron", table_name="alert_cases")
    op.drop_table("alert_cases")
    op.drop_index(
        "ix_derived_preventive_status_run_state",
        table_name="derived_preventive_status",
    )
    op.drop_index(
        "ix_derived_preventive_status_batch_padron",
        table_name="derived_preventive_status",
    )
    op.drop_table("derived_preventive_status")
    op.drop_index("ix_calculation_runs_batch_type", table_name="calculation_runs")
    op.drop_table("calculation_runs")

    op.create_table(
        "derived_alerts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("padron", sa.String(length=50), nullable=False),
        sa.Column("alert_code", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("severity", sa.String(length=30), nullable=True),
        sa.Column("source_key", sa.String(length=300), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_id", "source_key"),
    )
    op.create_index(
        "ix_derived_alerts_batch_padron",
        "derived_alerts",
        ["batch_id", "padron"],
    )
    op.create_table(
        "operation_alert_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("dismissal_reason", sa.Text(), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'reviewed', 'in_progress', 'resolved', 'dismissed')",
            name="ck_operation_alert_action_status",
        ),
        sa.CheckConstraint(
            "status <> 'dismissed' OR dismissal_reason IS NOT NULL",
            name="ck_operation_alert_dismissal_reason",
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["actors.id"]),
        sa.ForeignKeyConstraint(["alert_id"], ["derived_alerts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_operation_alert_actions_alert_date",
        "operation_alert_actions",
        ["alert_id", "occurred_at"],
    )
