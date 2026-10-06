"""Execution checklist for registered maintenance plans."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_ejecucion_plan_mp"
down_revision = "0004_paquete_proximo_mp"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "operation_maintenance_records",
        sa.Column("plan_batch_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "operation_maintenance_records",
        sa.Column("plan_family", sa.String(length=200), nullable=True),
    )
    op.add_column(
        "operation_maintenance_records",
        sa.Column("plan_rules_version", sa.String(length=100), nullable=True),
    )
    op.create_foreign_key(
        "fk_maintenance_record_plan_batch",
        "operation_maintenance_records",
        "import_batches",
        ["plan_batch_id"],
        ["id"],
    )
    op.create_table(
        "operation_maintenance_execution_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("maintenance_record_id", sa.Uuid(), nullable=False),
        sa.Column("plan_source_row", sa.Integer(), nullable=False),
        sa.Column("item_kind", sa.String(length=20), nullable=False),
        sa.Column("code", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("component", sa.String(length=300), nullable=False),
        sa.Column("system", sa.String(length=300), nullable=False),
        sa.Column("activity", sa.Text(), nullable=False),
        sa.Column("activity_types", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=16, scale=6), nullable=True),
        sa.Column("unit", sa.String(length=100), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.Column("observation", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "(completed AND observation IS NULL) OR "
            "(NOT completed AND length(trim(observation)) > 0)",
            name="ck_maintenance_execution_observation",
        ),
        sa.CheckConstraint(
            "item_kind IN ('change', 'task', 'pending')",
            name="ck_maintenance_execution_kind",
        ),
        sa.ForeignKeyConstraint(
            ["maintenance_record_id"],
            ["operation_maintenance_records.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("maintenance_record_id", "plan_source_row"),
    )
    op.create_index(
        "ix_operation_maintenance_execution_items_maintenance_record_id",
        "operation_maintenance_execution_items",
        ["maintenance_record_id"],
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.scalar(sa.text("SELECT count(*) FROM operation_maintenance_execution_items")):
        raise RuntimeError("Existen listas de ejecución; conservar su historia antes de revertir.")
    op.drop_index(
        "ix_operation_maintenance_execution_items_maintenance_record_id",
        table_name="operation_maintenance_execution_items",
    )
    op.drop_table("operation_maintenance_execution_items")
    op.drop_constraint(
        "fk_maintenance_record_plan_batch",
        "operation_maintenance_records",
        type_="foreignkey",
    )
    op.drop_column("operation_maintenance_records", "plan_rules_version")
    op.drop_column("operation_maintenance_records", "plan_family")
    op.drop_column("operation_maintenance_records", "plan_batch_id")
