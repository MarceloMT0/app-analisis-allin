"""External interventions, campaigns and preserved frequency exceptions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0035_component_interventions"
down_revision = "0034_liquid_consumption"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "operation_component_campaigns",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("items", JSONB(), nullable=False),
        sa.Column("notes", sa.String(2000), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("version > 0", name="ck_campaign_version"),
    )
    op.create_table(
        "operation_component_interventions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("request_signature", sa.String(64), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), sa.ForeignKey("operation_component_campaigns.id")),
        sa.Column("campaign_name", sa.String(200), nullable=False),
        sa.Column("padron", sa.String(50), nullable=False),
        sa.Column("component", sa.String(300), nullable=False),
        sa.Column("system", sa.String(300), nullable=False),
        sa.Column("code", sa.String(200), nullable=False),
        sa.Column("condition", sa.String(20), nullable=False),
        sa.Column("performed_on", sa.Date(), nullable=False),
        sa.Column("odometer_km", sa.Numeric(24, 6), nullable=False),
        sa.Column("life_km", sa.Numeric(24, 6), nullable=False),
        sa.Column("base_frequency_km", sa.Numeric(24, 6)),
        sa.Column("notes", sa.String(2000), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "request_id", "padron", "component", "system", name="uq_intervention_request"
        ),
        sa.CheckConstraint(
            "odometer_km >= 0 AND life_km > 0 AND version > 0", name="ck_intervention_values"
        ),
        sa.CheckConstraint("condition IN ('new', 'repair')", name="ck_intervention_condition"),
    )
    op.create_index(
        "ix_intervention_vehicle_component",
        "operation_component_interventions",
        ["padron", "component", "system", "performed_on"],
    )
    op.create_index(
        "ix_intervention_campaign", "operation_component_interventions", ["campaign_id"]
    )
    op.add_column(
        "operation_component_workspace",
        sa.Column(
            "family_frequencies", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
    )
    op.alter_column("operation_component_workspace", "family_frequencies", server_default=None)


def downgrade():
    op.drop_column("operation_component_workspace", "family_frequencies")
    op.drop_table("operation_component_interventions")
    op.drop_table("operation_component_campaigns")
