"""Last recognized use of an exact ERP code, bounded by the next component change."""

import math
from collections import defaultdict
from itertools import chain

from allin_core import erp_events as erp
from allin_core.component_progress import (
    ComponentContext,
    RecordedComponentChange,
    confirmed_change_odometer,
)

CODE_USAGE_VERSION = "component-code-usage-v2"


def empty_code_usage(code: str) -> dict:
    return {
        "code": code,
        "status": "sin_registro",
        "distance_km": None,
        "start": None,
        "end": None,
        "issues": [],
    }


def _odometer(value):
    return float(value) if value is not None and math.isfinite(value) and value > 0 else None


def _combine_change_evidence(previous, current):
    if previous is None:
        return current
    merged = {**previous, **current}
    for field in ("codes", "source_rows", "maintenance_record_ids"):
        merged[field] = sorted(set(previous[field]) | set(current[field]))
    return merged


def _erp_usage_evidence(context):
    for event in context.historical_events:
        day = erp.as_date(event[0])
        if day is None or day > context.cutoff:
            continue
        codes = sorted({erp.upper_key(code) for code in str(event[3]).split("|") if erp.key(code)})
        origin_rows = {
            row["row"]
            for code in codes
            for row in context.evidence_rows.get((event[2], event[0], event[1], code), [])
        }
        yield (
            event[2],
            event[6],
            event[7],
            {
                "date": day.isoformat(),
                "work_order": erp.key(event[1]) or None,
                "odometer_km": _odometer(event[9]),
                "codes": codes,
                "kind": "erp_evidence",
                "source_rows": sorted(origin_rows),
                "maintenance_record_ids": [],
            },
        )


def _confirmation_usage_evidence(context, recorded_changes):
    for change in recorded_changes:
        if change.performed_on > context.cutoff or not change.component:
            continue
        odometer = confirmed_change_odometer(change, context.km)
        yield (
            change.padron,
            change.component,
            change.system,
            {
                "date": change.performed_on.isoformat(),
                "work_order": erp.key(change.work_order) or None,
                "odometer_km": _odometer(odometer),
                "codes": [erp.upper_key(change.code)] if erp.key(change.code) else [],
                "kind": "app_confirmation",
                "source_rows": [],
                "maintenance_record_ids": [change.maintenance_record_id],
            },
        )


def _installation_usage_evidence(context):
    cutoff = context.cutoff.isoformat()
    for intervention in context.interventions:
        if intervention["condition"] != "new" or intervention["performed_on"] > cutoff:
            continue
        yield (
            intervention["padron"],
            intervention["component"],
            intervention["system"],
            {
                "date": intervention["performed_on"],
                "work_order": None,
                "odometer_km": _odometer(intervention["odometer_km"]),
                "codes": [intervention["code"]] if intervention["code"] else [],
                "kind": "manual_intervention",
                "source_rows": [],
                "maintenance_record_ids": [],
                "intervention_id": intervention["id"],
            },
        )


def _usage_groups(context, recorded_changes):
    groups = defaultdict(dict)
    evidence = chain(
        _erp_usage_evidence(context),
        _confirmation_usage_evidence(context, recorded_changes),
        _installation_usage_evidence(context),
    )
    for padron, component, system, change in evidence:
        key = padron, erp.upper_key(component), erp.upper_key(system)
        marker = change["date"], change["work_order"], change.get("intervention_id", "")
        by_marker = groups[key]
        by_marker[marker] = _combine_change_evidence(by_marker.get(marker), change)
    return groups


def _same_change_position(start, neighbors):
    marker = start["date"], start["odometer_km"]
    return any((other["date"], other["odometer_km"]) == marker for other in neighbors)


def _usage_evidence_issues(code, start, end, neighbors, ambiguous):
    issues = []
    if len(start["codes"]) != 1 or code in ambiguous:
        issues.append("El cambio no identifica un único código con clasificación resuelta.")
    if end and len(end["codes"]) > 1:
        issues.append("El siguiente cambio contiene varios códigos sin resolver.")
    if _same_change_position(start, neighbors):
        issues.append("Hay varios cambios el mismo día sin un orden verificable.")
    return issues


def _usage_distance_issues(start, end, end_km, reading):
    issues = []
    start_km = start["odometer_km"]
    if start_km is None or end_km is None:
        issues.append("Falta kilometraje utilizable para calcular el recorrido.")
    elif end_km < start_km:
        issues.append("El kilometraje final es menor que el del cambio.")
    if not end and reading and reading[0] < erp.as_date(start["date"]):
        issues.append("Falta kilometraje hasta la fecha del cambio.")
    return issues


def _usage_end_odometer(end, reading):
    if end:
        return end["odometer_km"]
    return _odometer(reading[2]) if reading else None


def _usage_row(scope, code, ordered, index, ambiguous, reading):
    padron, component, system = scope
    start = ordered[index]
    end = ordered[index + 1] if index + 1 < len(ordered) else None
    neighbors = ordered[max(0, index - 1) : index] + ([end] if end else [])
    issues = _usage_evidence_issues(code, start, end, neighbors, ambiguous)
    end_km = _usage_end_odometer(end, reading)
    issues.extend(_usage_distance_issues(start, end, end_km, reading))
    return {
        "padron": padron,
        "component": component,
        "system": system,
        "code": code,
        "status": "revisar" if issues else "reemplazado" if end else "en_uso",
        "distance_km": None if issues else round(end_km - start["odometer_km"], 3),
        "start": start,
        "end": end,
        "issues": issues,
    }


def _scope_usages(scope, changes, ambiguous, reading):
    ordered = sorted(
        changes, key=lambda row: (row["date"], row["odometer_km"] or 0, row["work_order"] or "")
    )
    latest = {code: index for index, event in enumerate(ordered) for code in event["codes"]}
    return [
        _usage_row(scope, code, ordered, index, ambiguous, reading)
        for code, index in latest.items()
    ]


def build_component_code_usages(
    context: ComponentContext, recorded_changes: list[RecordedComponentChange]
) -> list[dict]:
    """Compare the latest installation of each code to its next component change or cutoff."""
    readings = {}
    result = []
    for scope, changes in _usage_groups(context, recorded_changes).items():
        padron = scope[0]
        if padron not in readings:
            readings[padron] = next(
                (row for row in reversed(context.km.get(padron, ())) if row[0] <= context.cutoff),
                None,
            )
        result.extend(
            _scope_usages(scope, changes.values(), context.ambiguous_codes, readings[padron])
        )
    return result
