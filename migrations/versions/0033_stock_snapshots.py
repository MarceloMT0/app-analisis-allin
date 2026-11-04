"""Office deployment: 0033_stock_snapshots."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0033_stock_snapshots"
down_revision = "0032_source_captures"
branch_labels = None
depends_on = None


def upgrade():
    # Additive tables; existing actors and publications are preserved.
    op.create_table(
        "stock_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("capture_id", sa.Uuid(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("original_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "headers",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["capture_id"],
            ["source_captures.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("capture_id"),
    )
    op.create_table(
        "stock_rows",
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column(
            "row_number", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("quantity", sa.Numeric(), nullable=False),
        sa.Column(
            "payload",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id"],
            ["stock_snapshots.id"],
        ),
        sa.PrimaryKeyConstraint("snapshot_id", "row_number"),
    )
    # ### end Alembic commands ###


def downgrade():
    # Additive tables; existing actors and publications are preserved.
    op.drop_table("stock_rows")
    op.drop_table("stock_snapshots")
    # ### end Alembic commands ###
