"""Reuse unchanged vehicle cases while retaining fleet-wide liquid comparisons."""

import hashlib
from dataclasses import dataclass
from uuid import UUID

from allin_core.repeated_outputs import RepeatedOutputCase, _normalized, build_repeated_output_cases
from allin_persistence.bulk_publication import copy_stage_rows
from allin_persistence.models import DerivedRepeatedOutputCase
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.products import previous_preventive_marker
from sqlalchemy import insert, text

from allin_worker.phase_cache import canonical

MARKER = "repeated-blocks"


@dataclass
class RepeatedBlocks:
    signature: str
    blocks: dict[str, str]
    previous: UUID | None
    kept: set[str]
    liquids: set[str]
    cases: list[RepeatedOutputCase]


def previous_repeated_blocks(session):
    return previous_preventive_marker(session, "repeated", MARKER)


def _previous_blocks(phases, blocks, previous):
    if phases.force or not blocks or phases.session.get_bind().dialect.name != "postgresql":
        return None, {}
    return previous if previous is not None else previous_repeated_blocks(phases.session)


def _select_repeated_movements(movements, kept, liquids):
    if not kept:
        return movements
    return [
        movement
        for movement in movements
        if movement.padron not in kept or _normalized(movement.component) in liquids
    ]


def calculate_repeated_blocks(
    phases, movements, blocks, policies, dependencies, serialize, *, previous=None
):
    signature = hashlib.sha256(
        canonical(("repeated-blocks-v1", phases.rules("repeated", serialize), dependencies))
    ).hexdigest()
    origin, old = _previous_blocks(phases, blocks, previous)
    saved = old.get("blocks", {}) if old.get("signature") == signature else {}
    kept = {padron for padron, key in blocks.items() if key == saved.get(padron)}
    # Liquid windows compare vehicles and families for the same component.
    liquids = {
        _normalized(policy.component) for policy in policies if policy.policy_type == "liquid"
    }
    selected = _select_repeated_movements(movements, kept, liquids)
    cases = build_repeated_output_cases(selected, policies)
    return RepeatedBlocks(signature, blocks, origin, kept, liquids, cases)


def _write_postgresql_cases(session, run, result, serialize):
    table = DerivedRepeatedOutputCase.__table__
    columns = tuple(column.name for column in table.columns)
    stage = "allin_repeated_upload"
    copy_stage_rows(
        session,
        table,
        stage,
        columns,
        (dict(serialize(case, run.id, run.batch_id), id=i) for i, case in enumerate(result.cases)),
    )
    data = tuple(name for name in columns if name not in {"id", "calculation_run_id", "batch_id"})
    fields = ", ".join(data)
    keep = ""
    params = {"run": run.id, "batch": run.batch_id}
    if result.kept:
        keep = f"""
            UNION ALL
            SELECT id, {fields} FROM {table.name}
            WHERE calculation_run_id = :origin AND padron = ANY(:padrones)
              AND NOT (component = ANY(:liquids))
        """
        params.update(
            origin=result.previous, padrones=sorted(result.kept), liquids=sorted(result.liquids)
        )
    rows = session.execute(
        text(f"""
            INSERT INTO {table.name} (calculation_run_id, batch_id, {fields})
            SELECT :run, :batch, {fields}
            FROM (SELECT id, {fields} FROM pg_temp.{stage} {keep}) AS merged
            ORDER BY end_date DESC, padron COLLATE "C" DESC, component COLLATE "C" DESC, id
        """),
        params,
    ).rowcount
    if result.blocks:
        session.add(
            PublishedQueryData(
                calculation_run_id=run.id,
                kind=MARKER,
                identity="",
                payload={"signature": result.signature, "blocks": result.blocks},
            )
        )
    return rows - len(result.cases)


def _write_sqlite_cases(session, run, cases, serialize, chunk_size):
    for start in range(0, len(cases), chunk_size):
        session.execute(
            insert(DerivedRepeatedOutputCase),
            [serialize(case, run.id, run.batch_id) for case in cases[start : start + chunk_size]],
        )


def publish_repeated_blocks(session, run, result, serialize, chunk_size):
    cases = result.cases
    if session.get_bind().dialect.name == "postgresql":
        copied = _write_postgresql_cases(session, run, result, serialize)
    else:
        _write_sqlite_cases(session, run, cases, serialize, chunk_size)
        copied = 0
    return {"rows": len(cases) + copied, "rows_copied": copied, "vehicles_reused": len(result.kept)}
