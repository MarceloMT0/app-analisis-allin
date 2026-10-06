"""Operational overrides for family-plan sequence intervals."""

import sqlalchemy as sa
from alembic import op

revision = "0009_intervalos_secuencia_plan"
down_revision = "0008_ficha_vehiculo"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "operation_plan_sequence_intervals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("family", sa.String(length=200), nullable=False),
        sa.Column("current_maintenance", sa.String(length=30), nullable=False),
        sa.Column("next_maintenance", sa.String(length=30), nullable=False),
        sa.Column("interval_km", sa.Numeric(precision=16, scale=3), nullable=False),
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
        sa.UniqueConstraint("family", "current_maintenance"),
    )
    op.create_index(
        "ix_plan_sequence_intervals_active",
        "operation_plan_sequence_intervals",
        ["is_active", "family", "current_maintenance"],
    )


def downgrade() -> None:
    connection = op.get_bind()
    count = connection.scalar(sa.text("SELECT count(*) FROM operation_plan_sequence_intervals"))
    if count:
        raise RuntimeError(
            "Existen correcciones de intervalos del plan; conservar su historia antes de revertir."
        )
    op.drop_index(
        "ix_plan_sequence_intervals_active",
        table_name="operation_plan_sequence_intervals",
    )
    op.drop_table("operation_plan_sequence_intervals")
