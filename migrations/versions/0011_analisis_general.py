"""Published classified movements for Analysis General."""

import sqlalchemy as sa
from alembic import op

revision = "0011_analisis_general"
down_revision = "0010_control_independiente"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "derived_analysis_movements",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("calculation_run_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("movement_date", sa.Date(), nullable=False),
        sa.Column("movement_month", sa.String(length=7), nullable=False),
        sa.Column("work_order", sa.String(length=100), nullable=False),
        sa.Column("padron", sa.String(length=50), nullable=False),
        sa.Column("family", sa.String(length=200), nullable=False),
        sa.Column("code", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("movement_count", sa.Integer(), nullable=False),
        sa.Column("component", sa.String(length=300), nullable=False),
        sa.Column("system", sa.String(length=300), nullable=False),
        sa.Column("frequency_km", sa.Numeric(precision=16, scale=3), nullable=True),
        sa.Column("reference_price", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("currency", sa.String(length=20), nullable=False),
        sa.Column("estimated_cost", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("odometer_km", sa.Numeric(precision=16, scale=3), nullable=True),
        sa.ForeignKeyConstraint(
            ["calculation_run_id"], ["calculation_runs.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for suffix, column in (
        ("date", "movement_date"),
        ("family", "family"),
        ("system", "system"),
        ("component", "component"),
        ("padron", "padron"),
    ):
        op.create_index(
            f"ix_analysis_movements_run_{suffix}",
            "derived_analysis_movements",
            ["calculation_run_id", column],
        )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM derived_analysis_movements")):
        raise RuntimeError("Existen resultados de Analisis; conservarlos antes de revertir.")
    op.drop_table("derived_analysis_movements")
