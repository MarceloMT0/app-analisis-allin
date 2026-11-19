"""Materialize Analysis, reusing published blocks with verified source provenance."""

import hashlib
import inspect
from collections import defaultdict
from time import perf_counter

from allin_persistence import CalculationRun
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.products import product_run_id
from allin_persistence.sites import (
    PREPARATION_VERSION,
    copy_movement_blocks,
    copy_new_movements,
    insert_movements_with_sites,
    reserve_movement_ids,
)
from sqlalchemy import select

from allin_worker.phase_cache import canonical, module_digest

MARKER = "analysis-movement-blocks"
BLOCK_FORMAT = "analysis-movement-blocks-v1"


def movement_block_signatures(movements, keys, frequencies, serialize):
    if not keys:
        return {}
    rules = hashlib.sha256(
        canonical(
            (
                BLOCK_FORMAT,
                PREPARATION_VERSION,
                inspect.getsource(serialize),
                module_digest("allin_persistence.sites"),
            )
        )
    ).hexdigest()
    codes = defaultdict(set)
    for movement in movements:
        codes[movement.padron].add(movement.code)
    return {
        padron: hashlib.sha256(
            canonical(
                (
                    rules,
                    keys[padron],
                    {
                        code: (
                            (padron, code) in frequencies or code in frequencies,
                            frequencies.get((padron, code), frequencies.get(code)),
                        )
                        for code in active
                    },
                )
            )
        ).hexdigest()
        for padron, active in codes.items()
        if padron in keys
    }


def previous_blocks(session):
    previous = session.scalar(
        select(CalculationRun.id)
        .where(
            CalculationRun.status == "published",
            CalculationRun.calculation_type == "preventive_status",
        )
        .order_by(CalculationRun.published_at.desc(), CalculationRun.id)
        .limit(1)
    )
    if previous is not None:
        origin = product_run_id(session, previous, "analysis")
        marker = session.get(PublishedQueryData, (origin, MARKER, ""))
        if marker is not None:
            return origin, marker.payload
    return None, {}


def publish_movements(
    session,
    run,
    movements,
    signatures,
    serialize,
    chunk_size,
    *,
    previous=None,
    site_blocks=None,
):
    index = defaultdict(set)
    if previous is None:
        previous = previous_blocks(session) if signatures else (None, {})
    origin, saved = previous
    postgres = session.get_bind().dialect.name == "postgresql"
    kept = (
        {padron for padron, signature in signatures.items() if signature == saved.get(padron)}
        if postgres
        else set()
    )
    started = perf_counter()
    assignments = []
    changed = []
    if postgres:
        ids = reserve_movement_ids(session, len(movements))
        ordinals = defaultdict(int)
        for identity, movement in zip(ids, movements, strict=True):
            padron = movement.padron
            if padron in kept:
                ordinals[padron] += 1
                assignments.append((padron, ordinals[padron], identity))
            else:
                changed.append((identity, movement))
    count = copy_movement_blocks(session, origin, run, assignments, index)
    copied_ms = (perf_counter() - started) * 1000 if kept else 0
    if kept and site_blocks is not None:
        site_blocks.update(analysis_origin=origin, padrones=kept)
    movement_ms = attribute_ms = 0
    attributes = count
    if postgres:
        count, movement_ms, attribute_ms = copy_new_movements(
            session, run, changed, serialize, index
        )
        attributes += count
    else:
        for start in range(0, len(movements), chunk_size):
            chunk = movements[start : start + chunk_size]
            records = [serialize(m, run.id, run.batch_id) for m in chunk]
            count, write_ms, site_ms = insert_movements_with_sites(
                session, run.id, records, chunk, index
            )
            movement_ms += write_ms
            attribute_ms += site_ms
            attributes += count
    if signatures:
        session.add(
            PublishedQueryData(
                calculation_run_id=run.id, kind=MARKER, identity="", payload=signatures
            )
        )
    return index, {
        "rows": len(movements),
        "vehicles_copied": len(kept),
        "rows_copied": len(assignments),
        "attributions": attributes,
        "copy_ms": copied_ms,
        "insert_movement_ms": movement_ms,
        "insert_attribution_ms": attribute_ms,
    }
