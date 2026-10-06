"""Repeated-output cases and editable rolling quota policies."""

import sqlalchemy as sa
from alembic import op

revision = "0012_salidas_repetidas"
down_revision = "0011_analisis_general"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "derived_analysis_movements",
        sa.Column("unit", sa.String(50), nullable=False, server_default=""),
    )
    op.add_column(
        "derived_analysis_movements",
        sa.Column("condition", sa.String(30), nullable=False, server_default=""),
    )
    op.create_table(
        "operation_repeated_output_quota_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("component", sa.String(300), nullable=False),
        sa.Column("family", sa.String(200), nullable=False),
        sa.Column("policy_type", sa.String(30), nullable=False),
        sa.Column("unit", sa.String(50), nullable=False),
        sa.Column("quota_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("window_km", sa.Numeric(16, 3), nullable=False),
        sa.Column("tolerance_percent", sa.Numeric(10, 4), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "policy_type IN ('liquid', 'installed_units')", name="ck_output_quota_type"
        ),
        sa.CheckConstraint("quota_quantity > 0", name="ck_output_quota_quantity"),
        sa.CheckConstraint("window_km > 0", name="ck_output_quota_window"),
        sa.CheckConstraint(
            "tolerance_percent >= 0 AND tolerance_percent <= 1000", name="ck_output_quota_tolerance"
        ),
        sa.ForeignKeyConstraint(["created_by"], ["actors.id"]),
        sa.ForeignKeyConstraint(["updated_by"], ["actors.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("component", "family"),
    )
    op.create_index(
        "ix_output_quota_active",
        "operation_repeated_output_quota_policies",
        ["is_active", "family", "component"],
    )
    op.create_table(
        "derived_repeated_output_cases",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("calculation_run_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("case_key", sa.String(1000), nullable=False),
        sa.Column("case_type", sa.String(50), nullable=False),
        sa.Column("reason_code", sa.String(100), nullable=False),
        sa.Column("severity", sa.String(30), nullable=False),
        sa.Column("padron", sa.String(50), nullable=False),
        sa.Column("family", sa.String(200), nullable=False),
        sa.Column("component", sa.String(300), nullable=False),
        sa.Column("system", sa.String(300), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("start_km", sa.Numeric(16, 3)),
        sa.Column("end_km", sa.Numeric(16, 3)),
        sa.Column("quantity_total", sa.Numeric(18, 6)),
        sa.Column("unit", sa.String(50), nullable=False),
        sa.Column("event_count", sa.Integer(), nullable=False),
        sa.Column("codes", sa.JSON(), nullable=False),
        sa.Column("median_quantity", sa.Numeric(18, 6)),
        sa.Column("median_scope", sa.String(30), nullable=False),
        sa.Column("median_sample_count", sa.Integer(), nullable=False),
        sa.Column("days_between", sa.Integer()),
        sa.Column("km_between", sa.Numeric(16, 3)),
        sa.Column("frequency_km", sa.Numeric(16, 3)),
        sa.Column("life_percent", sa.Numeric(12, 4)),
        sa.Column("quota_quantity", sa.Numeric(18, 6)),
        sa.Column("tolerance_percent", sa.Numeric(10, 4)),
        sa.Column("effective_limit", sa.Numeric(18, 6)),
        sa.Column("window_km", sa.Numeric(16, 3)),
        sa.Column("excess_quantity", sa.Numeric(18, 6)),
        sa.Column("usage_percent", sa.Numeric(12, 4)),
        sa.Column("incomplete", sa.Boolean(), nullable=False),
        sa.Column("issues", sa.JSON(), nullable=False),
        sa.Column("events", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["calculation_run_id"], ["calculation_runs.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("calculation_run_id", "case_key"),
    )
    for suffix, column in (
        ("type", "case_type"),
        ("date", "end_date"),
        ("padron", "padron"),
        ("component", "component"),
    ):
        op.create_index(
            f"ix_repeated_output_cases_run_{suffix}",
            "derived_repeated_output_cases",
            ["calculation_run_id", column],
        )
    # Confirmed baseline from the current operation. It remains editable and audited
    # like every later app-managed policy.
    op.execute(
        sa.text("""
        INSERT INTO actors (id, display_name)
        VALUES ('00000000-0000-0000-0000-000000000001', 'Administrador local')
        ON CONFLICT (id) DO NOTHING
    """)
    )
    op.execute(
        sa.text("""
        INSERT INTO operation_repeated_output_quota_policies
            (id, component, family, policy_type, unit, quota_quantity, window_km,
             tolerance_percent, reason, is_active, version, created_by, updated_by)
        VALUES
            ('00000000-0000-0000-0000-000000000012', 'RESORTE ZAPATA DE FRENO',
             'VW 17230 WEICHAI WP7', 'installed_units', 'UN', 4, 20000, 0,
             'Configuración inicial confirmada durante la migración', true, 1,
             '00000000-0000-0000-0000-000000000001',
             '00000000-0000-0000-0000-000000000001')
        ON CONFLICT (component, family) DO NOTHING
    """)
    )
    op.execute(
        sa.text("""
        INSERT INTO audit_events
            (id, actor_id, entity_type, entity_id, action, previous_values, new_values)
        VALUES
            ('00000000-0000-0000-0000-000000000112',
             '00000000-0000-0000-0000-000000000001', 'repeated_output_quota',
             '00000000-0000-0000-0000-000000000012', 'output_quota_seeded', NULL,
             jsonb_build_object(
               'component', 'RESORTE ZAPATA DE FRENO',
               'family', 'VW 17230 WEICHAI WP7',
               'policy_type', 'installed_units',
               'unit', 'UN',
               'quota_quantity', 4,
               'window_km', 20000,
               'tolerance_percent', 0,
               'active', true,
               'version', 1
             ))
        ON CONFLICT (id) DO NOTHING
    """)
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM derived_repeated_output_cases")):
        raise RuntimeError(
            "Existen resultados de salidas repetidas; conservarlos antes de revertir."
        )
    op.drop_table("derived_repeated_output_cases")
    op.drop_table("operation_repeated_output_quota_policies")
    op.drop_column("derived_analysis_movements", "condition")
    op.drop_column("derived_analysis_movements", "unit")
