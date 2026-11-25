"""Publish historical intervals in chain order within the calculation transaction."""

from dataclasses import asdict, dataclass, field
from uuid import UUID

from allin_persistence.bulk_publication import copy_stage_rows, stage_row_writer
from allin_persistence.models import DerivedHistoricalLifeInterval
from sqlalchemy import insert, text


@dataclass
class HistoricalPublicationBlocks:
    previous: UUID | None = None
    kept: set[tuple[str, str, str]] = field(default_factory=set)


def publish_historical_rows(session, run, intervals, blocks, chunk_size):
    if not intervals:
        return {"intervals": 0, "intervals_copied": 0}
    if session.get_bind().dialect.name == "postgresql":
        return _publish_postgresql_intervals(session, run, intervals, blocks)
    for start in range(0, len(intervals), chunk_size):
        session.execute(
            insert(DerivedHistoricalLifeInterval),
            [
                dict(asdict(interval), calculation_run_id=run.id, batch_id=run.batch_id)
                for interval in intervals[start : start + chunk_size]
            ],
        )
    return {"intervals": len(intervals), "intervals_copied": 0}


def _publish_postgresql_intervals(session, run, intervals, blocks):
    table = DerivedHistoricalLifeInterval.__table__
    stage = "allin_historical_rows_upload"
    fields = tuple(
        column.name
        for column in table.columns
        if column.name not in {"id", "calculation_run_id", "batch_id"}
    )
    kept = blocks.kept if blocks.previous is not None else set()
    write = stage_row_writer(session, table, stage, ("id", *fields))
    # ORM inserts bind these values as doubles. Keep that cast before numeric rounding.
    km_fields = ("start_km", "end_km", "distance_km")
    alter = ", ".join(f"ALTER COLUMN {name} TYPE double precision" for name in km_fields)
    session.execute(text(f"ALTER TABLE pg_temp.{stage} {alter}"))
    written = write(
        dict({name: getattr(interval, name) for name in fields}, id=ordinal)
        for ordinal, interval in enumerate(intervals)
        if (interval.padron, interval.component, interval.system) not in kept
    )

    names = ", ".join(fields)
    staged_fields = ", ".join(
        f"fresh.{name}::numeric(16,3)" if name in km_fields else f"fresh.{name}" for name in fields
    )
    params = {"run": run.id, "batch": run.batch_id}
    if kept:
        chain_stage = "allin_historical_kept_chains"
        keys = ("padron", "component", "system")
        copy_stage_rows(
            session,
            table,
            chain_stage,
            keys,
            (dict(zip(keys, key, strict=True)) for key in sorted(kept)),
        )
        session.execute(text(f"ANALYZE pg_temp.{chain_stage}"))
        old_fields = ", ".join(f"old.{name}" for name in fields)
        # Sort only the chain keys and source IDs. Materializing the assigned IDs
        # keeps the published order without sending evidence JSON through the sort.
        statement = f"""
            WITH assigned AS MATERIALIZED (
                SELECT origin_id, retained,
                       nextval((
                           SELECT pg_get_serial_sequence('{table.name}', 'id')
                       )::regclass) AS id
                FROM (
                    SELECT id AS origin_id, padron, component, system, false AS retained
                    FROM pg_temp.{stage}
                    UNION ALL
                    SELECT old.id, old.padron, old.component, old.system, true
                    FROM {table.name} old
                    JOIN pg_temp.{chain_stage} USING (padron, component, system)
                    WHERE old.calculation_run_id = :previous
                ) positions
                ORDER BY padron COLLATE "C", component COLLATE "C", system COLLATE "C", origin_id
            )
            INSERT INTO {table.name} (id, calculation_run_id, batch_id, {names})
            SELECT assigned.id, :run, :batch, {old_fields}
            FROM assigned JOIN {table.name} old ON old.id = assigned.origin_id
            WHERE assigned.retained AND old.calculation_run_id = :previous
            UNION ALL
            SELECT assigned.id, :run, :batch, {staged_fields}
            FROM assigned JOIN pg_temp.{stage} fresh ON fresh.id = assigned.origin_id
            WHERE NOT assigned.retained
        """
        params["previous"] = blocks.previous
    else:
        statement = f"""
            INSERT INTO {table.name} (calculation_run_id, batch_id, {names})
            SELECT :run, :batch, {staged_fields}
            FROM pg_temp.{stage} fresh
            ORDER BY fresh.id
        """
    total = session.execute(text(statement), params).rowcount
    if total != len(intervals):
        raise ValueError("El origen publicado no contiene todas las cadenas históricas esperadas.")
    return {"intervals": total, "intervals_copied": total - written}
