"""Historical site attribution; do not rewrite existing publications."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0040_movement_sites"
down_revision = "0039_alert_query_indexes"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "derived_analysis_sites",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True),
        sa.Column(
            "calculation_run_id",
            sa.Uuid(),
            sa.ForeignKey("calculation_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "movement_id",
            sa.BigInteger(),
            sa.ForeignKey("derived_analysis_movements.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("site", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("movement_count", sa.Integer(), nullable=False),
        sa.Column("estimated_cost", sa.Numeric(20, 6)),
        sa.Column(
            "source_rows", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False
        ),
        sa.UniqueConstraint("movement_id", "site"),
    )
    op.create_index(
        "ix_analysis_sites_run_site",
        "derived_analysis_sites",
        ["calculation_run_id", "site", "movement_id"],
    )
    op.create_table(
        "derived_site_memberships",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True),
        sa.Column(
            "calculation_run_id",
            sa.Uuid(),
            sa.ForeignKey("calculation_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("domain", sa.String(30), nullable=False),
        sa.Column("identity", sa.String(100), nullable=False),
        sa.Column("site", sa.Text(), nullable=False),
        sa.UniqueConstraint("calculation_run_id", "domain", "identity", "site"),
    )
    op.create_index(
        "ix_site_memberships_lookup",
        "derived_site_memberships",
        ["calculation_run_id", "domain", "site", "identity"],
    )


def downgrade():
    op.drop_table("derived_site_memberships")
    op.drop_table("derived_analysis_sites")
