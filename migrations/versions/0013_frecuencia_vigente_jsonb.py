"""Single current plan frequency and PostgreSQL JSONB alignment."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0013_frecuencia_jsonb"
down_revision = "0012_salidas_repetidas"
branch_labels = None
depends_on = None


_REPEATED_OUTPUT_JSON_COLUMNS = ("codes", "issues", "events")


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for column in _REPEATED_OUTPUT_JSON_COLUMNS:
            op.alter_column(
                "derived_repeated_output_cases",
                column,
                existing_type=sa.JSON(),
                type_=postgresql.JSONB(astext_type=sa.Text()),
                existing_nullable=False,
                postgresql_using=f"{column}::jsonb",
            )

    # The next worker calculation initializes unambiguous Excel frequencies as
    # the app-owned current value. Later imports will never overwrite it.
    op.execute(
        sa.text("""
        INSERT INTO recalculation_jobs
            (id, batch_id, job_type, status, trigger_entity_type,
             trigger_entity_id, requested_by)
        SELECT
            '00000000-0000-0000-0000-000000000013', id,
            'preventive_status', 'pending', 'plan_frequency_initialization',
            '0013_frecuencia_jsonb',
            '00000000-0000-0000-0000-000000000001'
        FROM import_batches
        WHERE status = 'published'
        ORDER BY published_at DESC NULLS LAST, started_at DESC
        LIMIT 1
        ON CONFLICT (id) DO NOTHING
        """)
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for column in _REPEATED_OUTPUT_JSON_COLUMNS:
            op.alter_column(
                "derived_repeated_output_cases",
                column,
                existing_type=postgresql.JSONB(astext_type=sa.Text()),
                type_=sa.JSON(),
                existing_nullable=False,
                postgresql_using=f"{column}::json",
            )
