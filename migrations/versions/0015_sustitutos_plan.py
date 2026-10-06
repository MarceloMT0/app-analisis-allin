"""Editable substitute ERP codes for each primary plan code."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0015_sustitutos_plan"
down_revision = "0014_liquidos_historicos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "operation_plan_code_substitutions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("primary_code", sa.String(200), nullable=False),
        sa.Column("substitute_codes", postgresql.JSONB(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("primary_code"),
    )


def downgrade() -> None:
    op.drop_table("operation_plan_code_substitutions")
