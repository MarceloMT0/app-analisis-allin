"""Audited suggestion keywords, separate from versioned compatibility rules."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0022_palabras_clave_variantes"
down_revision = "0021_estado_codigos"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "operation_variant_keywords",
        sa.Column(
            "variant_id",
            sa.Uuid(),
            sa.ForeignKey("operation_component_variants.id"),
            primary_key=True,
        ),
        sa.Column("patterns", JSONB(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_variant_keywords_actor", "operation_variant_keywords", ["updated_by"])


def downgrade():
    op.drop_table("operation_variant_keywords")
