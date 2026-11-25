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


def _prior_context(previous, split):
    if split:
        return None, previous.get("keys", {}), previous.get("km_keys", {})
    if isinstance(previous, tuple) and len(previous) == 3:
        return previous
    return None, {}, {}


def _recorded_evidence(recorded, cutoff, sales_days):
    maintenance = defaultdict(list)
    last_evidence_day = sales_days.copy()
    for change in recorded:
        if change.performed_on <= cutoff:
            maintenance[change.padron].append(change)
            if change.odometer_km is None:
                day = change.performed_on
                last_evidence_day[change.padron] = max(
                    day, last_evidence_day.get(change.padron, day)
                )
    return maintenance, last_evidence_day


def _vehicle_event_keys(common, fleet, readings, prepared, recorded, cutoff):
    maintenance, last_evidence_day = _recorded_evidence(recorded, cutoff, prepared.last_days)
    empty = hashlib.sha256().hexdigest()

    # The full series remains available to Ficha without rebuilding earlier events.
    def evidence_km(padron):
        if padron not in last_evidence_day:
            return ""
        rows = readings[padron]
        end = bisect_right(rows, last_evidence_day[padron], key=lambda row: row.reading_date)
        return odometer_digest(
            (row.reading_date, row.distance_km, row.source_order) for row in rows[:end]
        )

    return {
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


def _restore_kept_events(archive, previous, kept, km_only):
    try:
        context = archive.read(previous, kept, kept - km_only)
    except READ_ERRORS:
        kept.clear()
        km_only.clear()
        return None
    archive.remember(previous, kept, km_only)
    return context


def _refresh_km_series(context, readings, changed):
    if not changed:
        return context
    return replace(
        context,
        km={**context.km, **{padron: cumulative_readings(readings[padron]) for padron in changed}},
    )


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
    old_context, old_keys, old_km = _prior_context(previous, split)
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
    prepared = sales_index()
    keys = _vehicle_event_keys(common, fleet, readings, prepared, recorded, cutoff)
    kept = {padron for padron, key in keys.items() if old_keys.get(padron) == key}
    km_only = {padron for padron in kept if old_km.get(padron) != km_signatures[padron]}
    if kept and split:
        old_context = _restore_kept_events(archive, previous, kept, km_only)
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
    counts["km_series_only"] = len(km_only)
    return _refresh_km_series(combined, readings, km_only), keys, km_signatures
