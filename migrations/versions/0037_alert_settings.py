"""Severe-alert settings and prospective technical references; no private seeds."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0037_alert_settings"
down_revision = "0036_intervention_quantity"
branch_labels = depends_on = None
JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    op.create_table(
        "operation_alert_settings",
        sa.Column("scope", sa.String(50), primary_key=True),
        sa.Column(
            "subject_id",
            sa.Uuid(),
            sa.ForeignKey("operation_compatibility_subjects.id"),
            unique=True,
        ),
        sa.Column("thresholds", JSON, nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
        sa.Column("compatibility_from", sa.Date()),
        sa.Column("repeated_from", sa.Date()),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("version > 0", name="ck_alert_settings_version"),
    )
    op.create_table(
        "alert_technical_snapshots",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("import_batches.id"), nullable=False),
        sa.Column("source_run_id", sa.Uuid(), sa.ForeignKey("calculation_runs.id"), nullable=False),
        sa.Column("observed_through", sa.Date(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", JSON, nullable=False),
    )


def downgrade():
    op.drop_table("alert_technical_snapshots")
    op.drop_table("operation_alert_settings")
