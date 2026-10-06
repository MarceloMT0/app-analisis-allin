"""Worker-published historical life summaries and interval evidence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0017_vida_historica"
down_revision = "0016_proyeccion_preventiva"
branch_labels = None
depends_on = None


def _identity_columns():
    return [
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "calculation_run_id",
            sa.Uuid(),
            sa.ForeignKey("calculation_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("import_batches.id"), nullable=False),
        sa.Column("component", sa.String(300), nullable=False),
        sa.Column("system", sa.String(300), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "derived_historical_life_snapshots",
        *_identity_columns(),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.UniqueConstraint("calculation_run_id", "component", "system"),
    )
    op.create_index(
        "ix_historical_snapshots_batch", "derived_historical_life_snapshots", ["batch_id"]
    )
    op.create_table(
        "derived_historical_life_intervals",
        *_identity_columns(),
        sa.Column("padron", sa.String(50), nullable=False),
        sa.Column("family", sa.String(200), nullable=False),
        sa.Column("code", sa.String(200), nullable=False),
        sa.Column("condition", sa.String(30), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("start_km", sa.Numeric(16, 3)),
        sa.Column("end_km", sa.Numeric(16, 3)),
        sa.Column("distance_km", sa.Numeric(16, 3)),
        sa.Column("valid", sa.Boolean(), nullable=False),
        sa.Column("issue", sa.Text(), nullable=False),
        sa.Column("evidence", postgresql.JSONB(), nullable=False),
    )
    op.create_index(
        "ix_historical_intervals_scope",
        "derived_historical_life_intervals",
        ["calculation_run_id", "component", "system", "end_date"],
    )
    op.create_index(
        "ix_historical_intervals_batch", "derived_historical_life_intervals", ["batch_id"]
    )


def downgrade() -> None:
    op.drop_table("derived_historical_life_intervals")
    op.drop_table("derived_historical_life_snapshots")
