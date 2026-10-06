"""Crea la persistencia inicial del piloto de Preventivos.

Revision ID: 0001_piloto_preventivos
Revises:
Create Date: 2026-09-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_piloto_preventivos"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "actors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "import_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_key", sa.String(length=100), nullable=False),
        sa.Column("source_path", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("source_created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("manifest", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("row_count", sa.BigInteger(), server_default="0", nullable=False),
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
            "status IN ('importing', 'published', 'failed')",
            name="ck_import_batches_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_key"),
    )

    op.create_table(
        "import_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_id", "file_name"),
    )
    op.create_index("ix_import_files_batch_id", "import_files", ["batch_id"])

    op.create_table(
        "import_source_rows",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("source_alias", sa.String(length=80), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_id", "source_alias", "source_row_number"),
    )
    op.create_index(
        "ix_import_source_rows_batch_alias",
        "import_source_rows",
        ["batch_id", "source_alias"],
    )

    op.create_table(
        "import_vehicles",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("padron", sa.String(length=50), nullable=False),
        sa.Column("plate", sa.String(length=50), nullable=True),
        sa.Column("operational_status", sa.String(length=100), nullable=True),
        sa.Column("family", sa.String(length=200), nullable=True),
        sa.Column("brand", sa.String(length=200), nullable=True),
        sa.Column("manufacture_year", sa.Integer(), nullable=True),
        sa.Column("fuel", sa.String(length=100), nullable=True),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_id", "padron"),
    )
    op.create_index("ix_import_vehicles_batch_id", "import_vehicles", ["batch_id"])
    op.create_index("ix_import_vehicles_batch_plate", "import_vehicles", ["batch_id", "plate"])
    op.create_index("ix_import_vehicles_padron", "import_vehicles", ["padron"])

    op.create_table(
        "import_odometer_readings",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("padron", sa.String(length=50), nullable=False),
        sa.Column("reading_date", sa.Date(), nullable=False),
        sa.Column("distance_km", sa.Numeric(precision=16, scale=3), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_import_odometer_batch_padron_date",
        "import_odometer_readings",
        ["batch_id", "padron", "reading_date"],
    )

    op.create_table(
        "import_maintenance_history",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("padron", sa.String(length=50), nullable=False),
        sa.Column("performed_on", sa.Date(), nullable=False),
        sa.Column("maintenance_type", sa.String(length=50), nullable=False),
        sa.Column("work_order", sa.String(length=100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_import_maintenance_batch_padron_date",
        "import_maintenance_history",
        ["batch_id", "padron", "performed_on"],
    )

    op.create_table(
        "operation_maintenance_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("padron", sa.String(length=50), nullable=False),
        sa.Column("maintenance_type", sa.String(length=50), nullable=False),
        sa.Column("performed_on", sa.Date(), nullable=False),
        sa.Column("odometer_km", sa.Integer(), nullable=False),
        sa.Column("work_order", sa.String(length=100), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'confirmed', 'voided')",
            name="ck_operation_maintenance_status",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["actors.id"]),
        sa.ForeignKeyConstraint(["updated_by"], ["actors.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_operation_maintenance_padron_date",
        "operation_maintenance_records",
        ["padron", "performed_on"],
    )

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
    op.create_index("ix_derived_alerts_batch_padron", "derived_alerts", ["batch_id", "padron"])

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

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("entity_type", sa.String(length=100), nullable=False),
        sa.Column("entity_id", sa.String(length=100), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("previous_values", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("new_values", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["actors.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_events_entity", "audit_events", ["entity_type", "entity_id"])


def downgrade() -> None:
    op.drop_index("ix_audit_events_entity", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_operation_alert_actions_alert_date", table_name="operation_alert_actions")
    op.drop_table("operation_alert_actions")
    op.drop_index("ix_derived_alerts_batch_padron", table_name="derived_alerts")
    op.drop_table("derived_alerts")
    op.drop_index(
        "ix_operation_maintenance_padron_date", table_name="operation_maintenance_records"
    )
    op.drop_table("operation_maintenance_records")
    op.drop_index(
        "ix_import_maintenance_batch_padron_date", table_name="import_maintenance_history"
    )
    op.drop_table("import_maintenance_history")
    op.drop_index("ix_import_odometer_batch_padron_date", table_name="import_odometer_readings")
    op.drop_table("import_odometer_readings")
    op.drop_index("ix_import_vehicles_padron", table_name="import_vehicles")
    op.drop_index("ix_import_vehicles_batch_plate", table_name="import_vehicles")
    op.drop_index("ix_import_vehicles_batch_id", table_name="import_vehicles")
    op.drop_table("import_vehicles")
    op.drop_index("ix_import_source_rows_batch_alias", table_name="import_source_rows")
    op.drop_table("import_source_rows")
    op.drop_index("ix_import_files_batch_id", table_name="import_files")
    op.drop_table("import_files")
    op.drop_table("import_batches")
    op.drop_table("actors")
