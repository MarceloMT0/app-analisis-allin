"""Read and write immutable payload blocks in the calculation transaction."""

from itertools import batched

from allin_persistence.bulk_publication import copy_stage_rows
from allin_persistence.performance_models import PhaseArtifact
from sqlalchemy import select, text
from sqlalchemy.dialects.sqlite import insert as sqlite_insert


def read_phase_blocks(session, phase, signatures):
    signatures = sorted(signatures)
    result = {}
    for start in range(0, len(signatures), 500):
        statement = select(PhaseArtifact.signature, PhaseArtifact.payload).where(
            PhaseArtifact.phase == phase,
            PhaseArtifact.signature.in_(signatures[start : start + 500]),
        )
        result.update(session.execute(statement).all())
    return result


def _write_binary_batches(session, table, run_id, phase, blobs, repair):
    # Pass compressed payloads as binary bytea arrays on the existing transaction.
    sql = f"""
        INSERT INTO {table.name} (signature, phase, source_run_id, payload)
        SELECT signature, %s, %s, payload
        FROM unnest(%s::varchar[], %b::bytea[]) AS blocks(signature, payload)
        ON CONFLICT (signature) DO UPDATE SET payload = excluded.payload
        WHERE {table.name}.signature = ANY(%s::varchar[])
    """
    repair_keys = sorted(repair)
    bind = session.connection()
    with bind.connection.driver_connection.cursor() as cursor:
        for batch in batched(blobs.items(), 128):
            keys, payloads = zip(*batch, strict=True)
            cursor.execute(sql, (phase, run_id, list(keys), list(payloads), repair_keys))


def write_phase_blocks(session, run_id, phase, stage, blobs, repair, *, binary=False):
    if not blobs:
        return
    table = PhaseArtifact.__table__
    repair = repair.intersection(blobs)
    postgres = session.get_bind().dialect.name == "postgresql"
    if postgres and binary:
        _write_binary_batches(session, table, run_id, phase, blobs, repair)
        return
    rows = (
        dict(signature=signature, phase=phase, source_run_id=run_id, payload=payload)
        for signature, payload in blobs.items()
    )
    if postgres:
        columns = ("signature", "phase", "source_run_id", "payload")
        copy_stage_rows(session, table, stage, columns, rows)
        session.execute(
            text(f"""
                INSERT INTO {table.name} (signature, phase, source_run_id, payload)
                SELECT signature, phase, source_run_id, payload FROM pg_temp.{stage}
                ON CONFLICT (signature) DO UPDATE SET payload = excluded.payload
                WHERE {table.name}.signature = ANY(:repair)
            """),
            {"repair": sorted(repair)},
        )
        session.execute(text(f"DROP TABLE pg_temp.{stage}"))
    else:
        statement = sqlite_insert(table)
        session.execute(statement.on_conflict_do_nothing(index_elements=["signature"]), list(rows))
        for signature in repair:
            session.execute(
                table.update()
                .where(table.c.signature == signature)
                .values(payload=blobs[signature])
            )
