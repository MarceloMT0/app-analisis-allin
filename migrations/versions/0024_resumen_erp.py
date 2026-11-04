"""ERP evidence summaries and transactional domain revisions."""

import sqlalchemy as sa
from alembic import op

revision = "0024_resumen_erp"
down_revision = "0023_mesa_componentes"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "query_preparations",
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("import_batches.id"), primary_key=True),
        sa.Column("kind", sa.String(60), primary_key=True),
        sa.Column("version", sa.String(60), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column(
            "prepared_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_table(
        "query_erp_codes",
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("import_batches.id"), primary_key=True),
        sa.Column("code", sa.String(200), primary_key=True),
        sa.Column("movement_count", sa.Integer(), nullable=False),
    )
    op.create_table(
        "query_erp_descriptions",
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("import_batches.id"), primary_key=True),
        sa.Column("code", sa.String(200), primary_key=True),
        sa.Column("description_key", sa.String(64), primary_key=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("movement_count", sa.Integer(), nullable=False),
        sa.Column("last_movement_date", sa.Date()),
        sa.Column("first_source_row", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "operation_domain_revisions",
        sa.Column("domain", sa.String(60), primary_key=True),
        sa.Column("version", sa.BigInteger(), nullable=False),
    )


def downgrade():
    for name in (
        "operation_domain_revisions",
        "query_erp_descriptions",
        "query_erp_codes",
        "query_preparations",
    ):
        op.drop_table(name)
