"""Independent kilometre policies for components outside active plans."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010_control_independiente"
down_revision = "0009_intervalos_secuencia_plan"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "operation_independent_component_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("component", sa.String(length=300), nullable=False),
        sa.Column("default_frequency_km", sa.Numeric(precision=16, scale=3), nullable=False),
        sa.Column("vary_by_code", sa.Boolean(), nullable=False),
        sa.Column("vary_by_family", sa.Boolean(), nullable=False),
        sa.Column("restrict_codes_by_family", sa.Boolean(), nullable=False),
        sa.Column(
            "frequency_rules", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("code_families", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["created_by"], ["actors.id"]),
        sa.ForeignKeyConstraint(["updated_by"], ["actors.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("component"),
    )
    op.create_index(
        "ix_independent_component_policies_active",
        "operation_independent_component_policies",
        ["is_active", "component"],
    )


def downgrade() -> None:
    connection = op.get_bind()
    count = connection.scalar(
        sa.text("SELECT count(*) FROM operation_independent_component_policies")
    )
    if count:
        raise RuntimeError(
            "Existen controles independientes; conservar su historia antes de revertir."
        )
    op.drop_index(
        "ix_independent_component_policies_active",
        table_name="operation_independent_component_policies",
    )
    op.drop_table("operation_independent_component_policies")
