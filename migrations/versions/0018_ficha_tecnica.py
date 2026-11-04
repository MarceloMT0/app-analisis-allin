"""Technical catalogs, independent vehicle corrections and explicit compatibility."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0018_ficha_tecnica"
down_revision = "0017_vida_historica"
branch_labels = None
depends_on = None


def _id():
    return sa.Column("id", sa.Uuid(), primary_key=True)


def _version():
    return sa.Column("version", sa.Integer(), nullable=False)


def _updated():
    return [
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    ]


def upgrade():
    op.create_table(
        "technical_values",
        _id(),
        sa.Column("attribute", sa.String(50), nullable=False),
        sa.Column("label", sa.String(300), nullable=False),
        sa.UniqueConstraint("attribute", "label"),
    )
    op.create_table(
        "technical_aliases",
        _id(),
        sa.Column("attribute", sa.String(50), nullable=False),
        sa.Column("label", sa.String(300), nullable=False),
        sa.Column("value_id", sa.Uuid(), sa.ForeignKey("technical_values.id"), nullable=False),
        _version(),
        sa.UniqueConstraint("attribute", "label"),
    )
    op.create_index("ix_technical_alias_value", "technical_aliases", ["value_id"])
    op.create_table(
        "operation_vehicle_technical_corrections",
        _id(),
        sa.Column("padron", sa.String(50), nullable=False),
        sa.Column("attribute", sa.String(50), nullable=False),
        sa.Column("value_id", sa.Uuid(), sa.ForeignKey("technical_values.id")),
        sa.Column("state", sa.String(30), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        _version(),
        sa.Column("reason", sa.String(2000), nullable=False),
        sa.Column("known_since", sa.DateTime(timezone=True), nullable=False),
        *_updated(),
        sa.UniqueConstraint("padron", "attribute"),
        sa.CheckConstraint(
            "state IN ('known', 'unknown', 'not_applicable')", name="ck_technical_state"
        ),
        sa.CheckConstraint(
            "(state = 'known' AND value_id IS NOT NULL) OR (state <> 'known' AND value_id IS NULL)",
            name="ck_technical_value_state",
        ),
    )
    op.create_index(
        "ix_technical_correction_value", "operation_vehicle_technical_corrections", ["value_id"]
    )
    op.create_index(
        "ix_technical_correction_actor", "operation_vehicle_technical_corrections", ["updated_by"]
    )
    op.create_table(
        "operation_compatibility_subjects",
        _id(),
        sa.Column("component", sa.String(300), nullable=False),
        sa.Column("system", sa.String(300), nullable=False),
        sa.Column("exclusions", JSONB(), nullable=False),
        _version(),
        sa.UniqueConstraint("component", "system"),
    )
    op.create_table(
        "operation_compatibility_policies",
        _id(),
        sa.Column(
            "subject_id",
            sa.Uuid(),
            sa.ForeignKey("operation_compatibility_subjects.id"),
            nullable=False,
        ),
        sa.Column("code", sa.String(200), nullable=False),
        sa.Column("alternatives", JSONB(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        _version(),
        sa.Column("reason", sa.String(2000), nullable=False),
        sa.Column("evidence", JSONB(), nullable=False),
        *_updated(),
        sa.UniqueConstraint("code"),
    )
    op.create_index(
        "ix_compatibility_policy_subject", "operation_compatibility_policies", ["subject_id"]
    )
    op.create_index(
        "ix_compatibility_policy_actor", "operation_compatibility_policies", ["updated_by"]
    )


def downgrade():
    for table in [
        "operation_compatibility_policies",
        "operation_compatibility_subjects",
        "operation_vehicle_technical_corrections",
        "technical_aliases",
        "technical_values",
    ]:
        op.drop_table(table)
