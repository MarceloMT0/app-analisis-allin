"""Published preventive projection snapshots."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0016_proyeccion_preventiva"
down_revision = "0015_sustitutos_plan"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "derived_projection_snapshots",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "calculation_run_id",
            sa.Uuid(),
            sa.ForeignKey("calculation_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("import_batches.id"), nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.UniqueConstraint("calculation_run_id", "horizon_days"),
    )


def downgrade() -> None:
    op.drop_table("derived_projection_snapshots")
