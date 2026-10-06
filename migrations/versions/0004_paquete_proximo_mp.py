"""Versioned next-MP package; previous calculations remain unchanged."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_paquete_proximo_mp"
down_revision = "0003_importacion_excel"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "derived_preventive_status", sa.Column("next_maintenance_package", postgresql.JSONB())
    )


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT count(*) FROM derived_preventive_status "
            "WHERE next_maintenance_package IS NOT NULL"
        )
    ):
        raise RuntimeError("Existen paquetes calculados; conservar su historia antes de revertir.")
    op.drop_column("derived_preventive_status", "next_maintenance_package")
