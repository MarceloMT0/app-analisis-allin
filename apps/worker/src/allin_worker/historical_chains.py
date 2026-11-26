"""Content-addressed historical intervals, separate from the publication index."""

import gzip
import json
import zlib
from dataclasses import fields
from datetime import date

from allin_core.historical_life import HistoricalLifeInterval
from allin_persistence.bulk_publication import copy_stage_rows
from allin_persistence.performance_models import PhaseArtifact
from sqlalchemy import select, text
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

CHAIN_FORMAT = "historical-chain-v1"
CHAIN_PHASE = "historical_chain"
INTERVAL_FIELDS = tuple(field.name for field in fields(HistoricalLifeInterval))
DATE_FIELDS = tuple(INTERVAL_FIELDS.index(name) for name in ("start_date", "end_date"))


def encode_intervals(intervals):
    rows = []
    for interval in intervals:
        row = [getattr(interval, name) for name in INTERVAL_FIELDS]
        for i in DATE_FIELDS:
            row[i] = row[i].isoformat()
        rows.append(row)
    return gzip.compress(
        json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode(),
        compresslevel=1,
        mtime=0,
    )


def decode_intervals(payload):
    try:
        rows = json.loads(gzip.decompress(payload))
    except zlib.error as error:
        raise gzip.BadGzipFile("Invalid DEFLATE stream in historical chain") from error
    if not isinstance(rows, list) or not rows:
        raise ValueError("A stored historical chain must include intervals")
    result = []
    for row in rows:
        if not isinstance(row, list):
            raise ValueError("Invalid interval in historical chain")
        for i in DATE_FIELDS:
            row[i] = date.fromisoformat(row[i])
        result.append(HistoricalLifeInterval(*row))
    return result


def chain_payloads(session, signatures):
    if not signatures:
        return {}
    if session.get_bind().dialect.name == "postgresql":
        return dict(
            session.execute(
                text("""
                    SELECT signature, payload FROM calculation_phase_artifacts
                    WHERE phase = :phase AND signature = ANY(:signatures)
                """),
                {"phase": CHAIN_PHASE, "signatures": sorted(signatures)},
            ).all()
        )
    signatures = sorted(signatures)
    payloads = {}
    for offset in range(0, len(signatures), 500):
        payloads.update(
            session.execute(
                select(PhaseArtifact.signature, PhaseArtifact.payload).where(
                    PhaseArtifact.phase == CHAIN_PHASE,
                    PhaseArtifact.signature.in_(signatures[offset : offset + 500]),
                )
            ).all()
        )
    return payloads


def save_chain_payloads(session, run_id, payloads, repair):
    if not payloads:
        return
    table = PhaseArtifact.__table__
    rows = (
        dict(signature=key, phase=CHAIN_PHASE, source_run_id=run_id, payload=payload)
        for key, payload in payloads.items()
    )
    if session.get_bind().dialect.name == "postgresql":
        stage = "allin_history_chain_upload"
        columns = tuple(column.name for column in table.columns)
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
    else:
        statement = sqlite_insert(table)
        session.execute(statement.on_conflict_do_nothing(index_elements=["signature"]), list(rows))
        for key in repair:
            session.execute(
                table.update().where(table.c.signature == key).values(payload=payloads[key])
            )
