"""Immutable liquid consumption facts."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0034_liquid_consumption"
down_revision = "0033_stock_snapshots"
branch_labels = None
depends_on = None


def upgrade():
    def run():
        return sa.Column(
            "calculation_run_id", sa.Uuid(), sa.ForeignKey("calculation_runs.id"), primary_key=True
        )

    op.create_table(
        "derived_liquid_daily_quantities",
        run(),
        sa.Column("liquid_id", sa.String(64), primary_key=True),
        sa.Column("padron", sa.String(50), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("unit", sa.String(100), primary_key=True),
        sa.Column("quantity", sa.Numeric(24, 6), nullable=False),
        sa.Column("issue", sa.String(500), nullable=False),
    )
    op.create_index(
        "ix_liquid_daily_period",
        "derived_liquid_daily_quantities",
        ["calculation_run_id", "liquid_id", "day", "unit"],
    )
    op.create_table(
        "derived_liquid_daily_distances",
        run(),
        sa.Column("padron", sa.String(50), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("distance_km", sa.Numeric(24, 6), nullable=False),
        sa.Column("invalid_count", sa.Integer(), nullable=False),
    )
    op.create_index(
        "ix_liquid_distance_period", "derived_liquid_daily_distances", ["calculation_run_id", "day"]
    )
    op.create_table(
        "derived_liquid_output_evidence",
        run(),
        sa.Column("liquid_id", sa.String(64), primary_key=True),
        sa.Column("source_row", sa.Integer(), primary_key=True),
        sa.Column("padron", sa.String(50), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("unit", sa.String(100), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 6), nullable=False),
        sa.Column(
            "payload", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False
        ),
    )
    op.create_index(
        "ix_liquid_evidence_period",
        "derived_liquid_output_evidence",
        ["calculation_run_id", "liquid_id", "padron", "day"],
    )


def downgrade():
    op.drop_table("derived_liquid_output_evidence")
    op.drop_table("derived_liquid_daily_distances")
    op.drop_table("derived_liquid_daily_quantities")
