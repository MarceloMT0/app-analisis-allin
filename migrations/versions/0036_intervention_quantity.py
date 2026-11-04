"""Number of pieces per external work item; independent of ERP consumption."""

import sqlalchemy as sa
from alembic import op

revision = "0036_intervention_quantity"
down_revision = "0035_component_interventions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "operation_component_interventions",
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_check_constraint(
        "ck_intervention_quantity",
        "operation_component_interventions",
        "quantity BETWEEN 1 AND 1000000",
    )


def downgrade():
    op.drop_constraint(
        "ck_intervention_quantity", "operation_component_interventions", type_="check"
    )
    op.drop_column("operation_component_interventions", "quantity")
