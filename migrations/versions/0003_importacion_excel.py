"""Upload jobs and atomic batch/calculation publication (no existing data removed)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_importacion_excel"
down_revision = "0002_calculo_preventivo"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_import_batches_status", "import_batches", type_="check")
    op.create_check_constraint(
        "ck_import_batches_status",
        "import_batches",
        "status IN ('importing', 'staged', 'published', 'failed')",
    )
    op.create_table(
        "excel_import_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("base_batch_id", sa.Uuid(), sa.ForeignKey("import_batches.id")),
        sa.Column("result_batch_id", sa.Uuid(), sa.ForeignKey("import_batches.id")),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("selected_files", postgresql.JSONB(), nullable=False),
        sa.Column("uploaded_files", postgresql.JSONB(), nullable=False),
        sa.Column("report", postgresql.JSONB(), nullable=False),
        sa.Column("error_message", sa.Text()),
        sa.Column("requested_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('receiving', 'queued', 'validating', 'ready', 'approved', "
            "'importing', 'completed', 'unchanged', 'failed', 'cancelled')",
            name="ck_excel_import_jobs_status",
        ),
    )
    op.create_index(
        "ix_excel_import_jobs_status_created", "excel_import_jobs", ["status", "created_at"]
    )


def downgrade() -> None:
    # Never discard a pending upload, its audit history, or a staged batch implicitly.
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM excel_import_jobs")):
        raise RuntimeError("Existen importaciones Excel; conservar su historial antes de revertir.")
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM import_batches WHERE status = 'staged'")):
        raise RuntimeError("Existen lotes preparados sin publicar.")
    op.drop_table("excel_import_jobs")
    op.drop_constraint("ck_import_batches_status", "import_batches", type_="check")
    op.create_check_constraint(
        "ck_import_batches_status",
        "import_batches",
        "status IN ('importing', 'published', 'failed')",
    )
