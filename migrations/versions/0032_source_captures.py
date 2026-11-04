"""Office deployment: 0032_source_captures."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0032_source_captures"
down_revision = "0031_office_auth"
branch_labels = None
depends_on = None


def upgrade():
    # Additive tables; existing actors and publications are preserved.
    op.create_table(
        "source_captures",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("identity", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("target_day", sa.Date(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column(
            "manifest",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("packet_path", sa.Text(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("loaded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "source IN ('kilometraje', 'salidas', 'stock')", name="ck_capture_source"
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["excel_import_jobs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("identity"),
    )
    op.create_index(op.f("ix_source_captures_job_id"), "source_captures", ["job_id"], unique=False)
    op.create_index(op.f("ix_source_captures_source"), "source_captures", ["source"], unique=False)
    op.create_index(op.f("ix_source_captures_status"), "source_captures", ["status"], unique=False)
    op.create_index(
        op.f("ix_source_captures_target_day"), "source_captures", ["target_day"], unique=False
    )
    # ### end Alembic commands ###


def downgrade():
    # Additive tables; existing actors and publications are preserved.
    op.drop_index(op.f("ix_source_captures_target_day"), table_name="source_captures")
    op.drop_index(op.f("ix_source_captures_status"), table_name="source_captures")
    op.drop_index(op.f("ix_source_captures_source"), table_name="source_captures")
    op.drop_index(op.f("ix_source_captures_job_id"), table_name="source_captures")
    op.drop_table("source_captures")
    # ### end Alembic commands ###
