"""Complete alert lookup indexes without rewriting applied migrations or data."""

from alembic import op

revision = "0039_alert_query_indexes"
down_revision = "0038_operational_alerts"
branch_labels = depends_on = None

INDEXES = (
    ("ix_alert_cases_subject_id", "alert_cases", ["subject_id"]),
    ("ix_alert_snapshot_latest", "alert_technical_snapshots", ["captured_at", "id"]),
    ("ix_alert_snapshot_batch", "alert_technical_snapshots", ["batch_id"]),
    ("ix_alert_snapshot_source", "alert_technical_snapshots", ["source_run_id"]),
    ("ix_alert_simulation_source", "operation_alert_simulations", ["source_run_id"]),
)


def upgrade():
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns)


def downgrade():
    for name, table, _ in reversed(INDEXES):
        op.drop_index(name, table)
