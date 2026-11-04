"""Versioned alert episodes and published evidence, preserving legacy cases."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0038_operational_alerts"
down_revision = "0037_alert_settings"
branch_labels = depends_on = None
JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    for column in (
        sa.Column("kind", sa.String(30)),
        sa.Column("subject_id", sa.Uuid(), sa.ForeignKey("operation_compatibility_subjects.id")),
        sa.Column("logical_key", sa.String(64)),
        sa.Column("episode", sa.Integer()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    ):
        op.add_column("alert_cases", column)
    op.create_index("ix_alert_cases_kind", "alert_cases", ["kind"])
    op.create_index("ix_alert_cases_logical_key", "alert_cases", ["logical_key"])
    op.create_unique_constraint("uq_alert_case_episode", "alert_cases", ["logical_key", "episode"])
    for column in (
        sa.Column("condition_state", sa.String(30)),
        sa.Column("family", sa.String(200)),
        sa.Column("event_date", sa.Date()),
        sa.Column("magnitude", sa.Numeric(24, 6)),
        sa.Column("search_text", sa.Text()),
        sa.Column("payload", JSON),
    ):
        op.add_column("derived_alert_occurrences", column)
    op.create_index(
        "ix_alert_occurrences_condition",
        "derived_alert_occurrences",
        ["calculation_run_id", "condition_state", "event_date"],
    )
    op.create_table(
        "derived_operational_alert_evidence",
        sa.Column(
            "occurrence_id",
            sa.Uuid(),
            sa.ForeignKey("derived_alert_occurrences.id"),
            primary_key=True,
        ),
        sa.Column("ordinal", sa.Integer(), primary_key=True),
        sa.Column("payload", JSON, nullable=False),
    )
    op.create_table(
        "operation_alert_simulations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column("source_run_id", sa.Uuid(), sa.ForeignKey("calculation_runs.id"), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("request", JSON, nullable=False),
        sa.Column("revisions", JSON, nullable=False),
        sa.Column("result", JSON),
        sa.Column("error", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_alert_simulation_actor", "operation_alert_simulations", ["actor_id"])


def downgrade():
    op.drop_table("operation_alert_simulations")
    op.drop_table("derived_operational_alert_evidence")
    op.drop_index("ix_alert_occurrences_condition", "derived_alert_occurrences")
    for name in ("payload", "search_text", "magnitude", "event_date", "family", "condition_state"):
        op.drop_column("derived_alert_occurrences", name)
    op.drop_constraint("uq_alert_case_episode", "alert_cases", type_="unique")
    op.drop_index("ix_alert_cases_logical_key", "alert_cases")
    op.drop_index("ix_alert_cases_kind", "alert_cases")
    for name in ("version", "episode", "logical_key", "subject_id", "kind"):
        op.drop_column("alert_cases", name)
