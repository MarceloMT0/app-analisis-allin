"""Select vehicle inputs for daily rebuilds of the shared component context."""

import hashlib
from bisect import bisect_right
from collections import defaultdict
from dataclasses import replace

from allin_core.component_progress import (
    build_component_context,
    cumulative_readings,
    merge_context_vehicles,
)
from allin_core.source_fingerprints import odometer_digest

from allin_worker.event_artifacts import READ_ERRORS
from allin_worker.phase_cache import canonical


def build_scoped_context(
    phases,
    plan_rows,
    master_rows,
    sales,
    fleet,
    readings,
    km_signatures,
    cutoff,
    recorded,
    policies,
    liquid_families,
    reconcile,
    counts,
    *,
    sales_index,
    archive,
    previous_phase="events",
):
    def calculate(sales_rows, selected_fleet, selected_km, selected_recorded):
        return build_component_context(
            plan_rows,
            master_rows,
            sales_rows,
            selected_fleet,
            selected_km,
            cutoff,
            selected_recorded,
            policies,
            output_interval_families=liquid_families,
            reconcile=reconcile,
        )

    archive.reset()
    if phases.force:
        return calculate(sales, fleet, readings, recorded), {}, {}

    previous = phases.previous_payload(previous_phase, timings=archive.timings)
    split = archive.split(previous)
    if split:
        old_context, old_keys, old_km = None, previous.get("keys", {}), previous.get("km_keys", {})
    else:
        old_context, old_keys, old_km = (
            previous if isinstance(previous, tuple) and len(previous) == 3 else (None, {}, {})
        )
    common = hashlib.sha256(
        canonical(
            (
                phases.rules("events", build_scoped_context, merge_context_vehicles),
                plan_rows,
                master_rows,
                policies,
                liquid_families,
            )
        )
    ).hexdigest()
    maintenance = defaultdict(list)
    prepared = sales_index()
    last_evidence_day = prepared.last_days.copy()
    empty = hashlib.sha256().hexdigest()
    for change in recorded:
        if change.performed_on <= cutoff:
            maintenance[change.padron].append(change)
            if change.odometer_km is None:
                day = change.performed_on
                last_evidence_day[change.padron] = max(
                    day, last_evidence_day.get(change.padron, day)
                )

    # The context keeps the entire odometer series for Ficha. An appended
    # reading can update that series without changing a prior ERP event.
    def evidence_km(padron):
        if padron not in last_evidence_day:
            return ""
        rows = readings[padron]
        day = last_evidence_day[padron]
        end = bisect_right(rows, day, key=lambda row: row.reading_date)
        return odometer_digest(
            (row.reading_date, row.distance_km, row.source_order) for row in rows[:end]
        )

    keys = {
        padron: hashlib.sha256(
            canonical(
                (
                    common,
                    row,
                    prepared.operational.get(padron, empty),
                    evidence_km(padron),
                    maintenance[padron],
                )
            )
        ).hexdigest()
        for padron, row in fleet.items()
    }
    kept = {padron for padron, key in keys.items() if old_keys.get(padron) == key}
    km_only = {padron for padron in kept if old_km.get(padron) != km_signatures[padron]}
    if kept and split:
        try:
            old_context = archive.read(previous, kept, kept - km_only)
        except READ_ERRORS:
            kept.clear()
            km_only.clear()
        else:
            archive.remember(previous, kept, km_only)
    changed = keys.keys() - kept
    counts.update(
        conserved=len(kept), rebuilt=len(changed), removed=len(old_keys.keys() - keys.keys())
    )
    if not kept:
        return calculate(sales, fleet, readings, recorded), keys, km_signatures
    current = calculate(
        prepared.rows_for(changed),
        {padron: fleet[padron] for padron in changed},
        {padron: readings[padron] for padron in changed},
        [change for change in recorded if change.padron in changed],
    )
    combined = merge_context_vehicles(old_context, current, kept)
    if km_only:
        combined = replace(
            combined,
            km={
                **combined.km,
                **{padron: cumulative_readings(readings[padron]) for padron in km_only},
            },
        )
    counts["km_series_only"] = len(km_only)
    return combined, keys, km_signatures
