"""Operational component classifications and family frequencies."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007_gestion_componentes"
down_revision = "0006_mp_fecha_sin_kilometraje"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "operation_component_classifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=200), nullable=False),
        sa.Column("component", sa.String(length=300), nullable=False),
        sa.Column("system", sa.String(length=300), nullable=False),
        sa.Column(
            "equivalent_codes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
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
        sa.UniqueConstraint("code"),
    )
    op.create_index(
        "ix_component_classifications_active",
        "operation_component_classifications",
        ["is_active", "code"],
    )
    op.create_table(
        "operation_component_frequencies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("component", sa.String(length=300), nullable=False),
        sa.Column("family", sa.String(length=200), nullable=False),
        sa.Column("frequency_km", sa.Numeric(precision=16, scale=3), nullable=False),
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
        sa.UniqueConstraint("component", "family"),
    )
    op.create_index(
        "ix_component_frequencies_active",
        "operation_component_frequencies",
        ["is_active", "component", "family"],
    )


def downgrade() -> None:
    connection = op.get_bind()
    count = connection.scalar(
        sa.text(
            "SELECT (SELECT count(*) FROM operation_component_classifications) + "
            "(SELECT count(*) FROM operation_component_frequencies)"
        )
    )
    if count:
        raise RuntimeError(
            "Existen correcciones de componentes; conservar su historia antes de revertir."
        )
    op.drop_index(
        "ix_component_frequencies_active", table_name="operation_component_frequencies"
    )
    op.drop_table("operation_component_frequencies")
    op.drop_index(
        "ix_component_classifications_active",
        table_name="operation_component_classifications",
    )
    op.drop_table("operation_component_classifications")
