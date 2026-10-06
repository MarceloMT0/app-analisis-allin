"""Versioned component sheet for the Ficha module."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008_ficha_vehiculo"
down_revision = "0007_gestion_componentes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "derived_preventive_status",
        sa.Column("vehicle_component_sheet", postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT count(*) FROM derived_preventive_status "
            "WHERE vehicle_component_sheet IS NOT NULL"
        )
    ):
        raise RuntimeError("Existen fichas calculadas; conservar su historia antes de revertir.")
    op.drop_column("derived_preventive_status", "vehicle_component_sheet")
