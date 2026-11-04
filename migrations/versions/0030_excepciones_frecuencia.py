"""Technical frequency exceptions by stable variant; preserve previous settings."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0030_excepciones_frecuencia"
down_revision = "0029_minimos_heredados"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "operation_component_workspace",
        sa.Column(
            "frequency_exceptions", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
    )
    op.alter_column("operation_component_workspace", "frequency_exceptions", server_default=None)


def downgrade():
    op.drop_column("operation_component_workspace", "frequency_exceptions")
