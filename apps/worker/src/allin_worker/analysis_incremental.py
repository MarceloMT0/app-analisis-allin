"""Rebuild Analysis for vehicles whose movement or cumulative KM inputs changed."""

import hashlib
from bisect import bisect_right

from allin_core import build_analysis_movements

from allin_worker.phase_cache import canonical


def movement_order(movement):
    return (
        movement.work_order,
        movement.padron,
        movement.code,
        movement.movement_date,
        movement.description,
    )


def reconcile_analysis(
    phases,
    plan_rows,
    master_rows,
    sales_rows,
    fleet,
    odometer,
    cutoff,
    reconcile,
    counts,
    *,
    sales_index,
    archive,
):
    archive.reset()
    if phases.force:
        return (
            build_analysis_movements(
                plan_rows, master_rows, sales_rows, fleet, odometer, cutoff, reconcile=reconcile
            ),
            {},
        )
    previous = phases.previous_payload("analysis_net", timings=archive.timings)
    split = archive.split(previous)
    if split:
        previous_moves, previous_keys = [], previous.get("keys", {})
    else:
        previous_moves, previous_keys = (
            previous if isinstance(previous, tuple) and len(previous) == 2 else ([], {})
        )
    common = hashlib.sha256(
        canonical((phases.rules("analysis_net", reconcile_analysis, movement_order), master_rows))
    ).hexdigest()
    prepared = sales_index()

    keys = {}
    shared = set()
    for padron, day in prepared.last_days.items():
        history = odometer.get(padron, [])
        limit = bisect_right(history, day, key=lambda row: row[0])
        keys[padron] = hashlib.sha256(
            canonical((common, fleet[padron], prepared.full[padron], history[:limit]))
        ).hexdigest()
        if previous_keys.get(padron) == keys[padron]:
            shared.add(padron)
    if shared and split:
        previous_moves, failed = archive.retain(previous, shared)
        shared.difference_update(failed)
    changed = keys.keys() - shared
    current = build_analysis_movements(
        plan_rows,
        master_rows,
        sales_rows if not shared else prepared.rows_for(changed),
        {padron: fleet[padron] for padron in changed},
        {padron: odometer.get(padron, []) for padron in changed},
        cutoff,
        reconcile=reconcile,
    )
    if shared:
        current.extend(row for row in previous_moves if row.padron in shared)
        current.sort(key=movement_order)
    counts.update(
        conserved=len(shared),
        rebuilt=len(changed),
        removed=len(previous_keys.keys() - keys.keys()),
    )
    return current, keys
