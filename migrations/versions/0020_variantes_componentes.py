"""Named products and explicit inherited compatibility, without inferring memberships."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0020_variantes_componentes"
down_revision = "0019_compatibilidad_publicada"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "operation_component_variants",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "subject_id",
            sa.Uuid(),
            sa.ForeignKey("operation_compatibility_subjects.id"),
            nullable=False,
        ),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("alternatives", JSONB(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("subject_id", "name"),
    )
    for suffix, column in (("subject", "subject_id"), ("actor", "updated_by")):
        op.create_index(f"ix_component_variant_{suffix}", "operation_component_variants", [column])
    op.add_column(
        "operation_compatibility_policies", sa.Column("variant_id", sa.Uuid(), nullable=True)
    )
    op.add_column(
        "operation_compatibility_policies",
        sa.Column("inherit_variant", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("operation_compatibility_policies", "inherit_variant", server_default=None)
    op.create_foreign_key(
        "fk_policy_variant",
        "operation_compatibility_policies",
        "operation_component_variants",
        ["variant_id"],
        ["id"],
    )
    op.create_index(
        "ix_compatibility_policy_variant", "operation_compatibility_policies", ["variant_id"]
    )
    op.create_check_constraint(
        "ck_policy_variant_inheritance",
        "operation_compatibility_policies",
        "NOT inherit_variant OR variant_id IS NOT NULL",
    )


def downgrade():
    # Inherited declarations remain explicit declarations when rolling back.
    op.execute(
        "UPDATE operation_compatibility_policies p SET alternatives = v.alternatives, "
        "is_active = p.is_active AND v.is_active FROM operation_component_variants v "
        "WHERE p.variant_id = v.id AND p.inherit_variant"
    )
    op.drop_constraint(
        "ck_policy_variant_inheritance", "operation_compatibility_policies", type_="check"
    )
    op.drop_index("ix_compatibility_policy_variant", "operation_compatibility_policies")
    op.drop_constraint("fk_policy_variant", "operation_compatibility_policies", type_="foreignkey")
    op.drop_column("operation_compatibility_policies", "inherit_variant")
    op.drop_column("operation_compatibility_policies", "variant_id")
    op.drop_table("operation_component_variants")
