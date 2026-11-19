"""Explicit component tracking, independent of individual code lifecycle."""

import sqlalchemy as sa
from alembic import op

revision = "0041_component_tracking"
down_revision = "0040_movement_sites"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("operation_component_workspace", sa.Column("ficha_tracking", sa.Boolean()))


def downgrade():
    op.drop_column("operation_component_workspace", "ficha_tracking")
