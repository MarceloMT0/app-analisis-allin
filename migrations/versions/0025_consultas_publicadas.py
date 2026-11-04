"""Publication-pinned query representations."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0025_consultas_publicadas"
down_revision = "0024_resumen_erp"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "published_query_data",
        sa.Column(
            "calculation_run_id", sa.Uuid(), sa.ForeignKey("calculation_runs.id"), primary_key=True
        ),
        sa.Column("kind", sa.String(60), primary_key=True),
        sa.Column("identity", sa.String(300), primary_key=True),
        sa.Column("payload", JSONB(), nullable=False),
    )


def downgrade():
    op.drop_table("published_query_data")
