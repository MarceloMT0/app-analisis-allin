"""Reuse unchanged vehicle cases while retaining fleet-wide liquid comparisons."""

import hashlib
from dataclasses import dataclass
from uuid import UUID

from allin_core.repeated_outputs import RepeatedOutputCase, _normalized, build_repeated_output_cases
from allin_persistence.bulk_publication import copy_stage_rows
from allin_persistence.models import CalculationRun, DerivedRepeatedOutputCase
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.products import product_run_id
from sqlalchemy import insert, select, text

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
    latest = session.scalar(
        select(CalculationRun.id)
        .where(
            CalculationRun.status == "published",
            CalculationRun.calculation_type == "preventive_status",
        )
        .order_by(CalculationRun.published_at.desc(), CalculationRun.id)
        .limit(1)
    )
    if latest is not None:
        origin = product_run_id(session, latest, "repeated")
        marker = session.get(PublishedQueryData, (origin, MARKER, ""))
        if marker is not None:
            return origin, marker.payload
    return None, {}


def calculate_repeated_blocks(
    phases, movements, blocks, policies, dependencies, serialize, *, previous=None
):
    signature = hashlib.sha256(
        canonical(("repeated-blocks-v1", phases.rules("repeated", serialize), dependencies))
    ).hexdigest()
    postgres = phases.session.get_bind().dialect.name == "postgresql"
    origin, old = (None, {})
    if postgres and blocks and not phases.force:
        origin, old = previous if previous is not None else previous_repeated_blocks(phases.session)
    saved = old.get("blocks", {}) if old.get("signature") == signature else {}
    kept = {padron for padron, key in blocks.items() if key == saved.get(padron)}
    # Liquid windows compare vehicles and families for the same component.
    liquids = {
        _normalized(policy.component) for policy in policies if policy.policy_type == "liquid"
    }
    selected = (
        [
            movement
            for movement in movements
            if movement.padron not in kept or _normalized(movement.component) in liquids
        ]
        if kept
        else movements
    )
    cases = build_repeated_output_cases(selected, policies)
    return RepeatedBlocks(signature, blocks, origin, kept, liquids, cases)


def publish_repeated_blocks(session, run, result, serialize, chunk_size):
    model = DerivedRepeatedOutputCase
    cases = result.cases
    copied = 0
    if session.get_bind().dialect.name == "postgresql":
        table = model.__table__
        columns = tuple(column.name for column in table.columns)
        stage = "allin_repeated_upload"
        copy_stage_rows(
            session,
            table,
            stage,
            columns,
            (dict(serialize(case, run.id, run.batch_id), id=i) for i, case in enumerate(cases)),
        )
        data = tuple(
            name for name in columns if name not in {"id", "calculation_run_id", "batch_id"}
        )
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
        copied = rows - len(cases)
        if result.blocks:
            session.add(
                PublishedQueryData(
                    calculation_run_id=run.id,
                    kind=MARKER,
                    identity="",
                    payload={"signature": result.signature, "blocks": result.blocks},
                )
            )
    else:
        for start in range(0, len(cases), chunk_size):
            session.execute(
                insert(model),
                [
                    serialize(case, run.id, run.batch_id)
                    for case in cases[start : start + chunk_size]
                ],
            )
    return {"rows": len(cases) + copied, "rows_copied": copied, "vehicles_reused": len(result.kept)}
