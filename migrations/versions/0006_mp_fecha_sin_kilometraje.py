"""Allow registered maintenance to wait for imported odometer data."""

import sqlalchemy as sa
from alembic import op

revision = "0006_mp_fecha_sin_kilometraje"
down_revision = "0005_ejecucion_plan_mp"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "operation_maintenance_records",
        "odometer_km",
        existing_type=sa.Integer(),
        nullable=True,
    )


def downgrade() -> None:
    connection = op.get_bind()
    missing = connection.scalar(
        sa.text(
            "SELECT count(*) FROM operation_maintenance_records WHERE odometer_km IS NULL"
        )
    )
    if missing:
        raise RuntimeError(
            "Existen MP sin kilometraje; complete esos datos antes de revertir la migracion."
        )
    op.alter_column(
        "operation_maintenance_records",
        "odometer_km",
        existing_type=sa.Integer(),
        nullable=False,
    )
