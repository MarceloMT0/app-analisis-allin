"""Last recognized use of an exact ERP code, bounded by the next component change."""

import math
from collections import defaultdict

from allin_core import erp_events as erp
from allin_core.component_progress import ComponentContext, RecordedComponentChange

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


def build_component_code_usages(
    context: ComponentContext, recorded_changes: list[RecordedComponentChange]
) -> list[dict]:
    """Use operational events (minimums/cancellations applied), never refill intervals.

    App confirmations and ERP evidence of the same day/work order are one change;
    the explicit app odometer takes precedence. Distinct codes remain ambiguous.
    """
    groups = defaultdict(dict)

    def add(padron, component, system, evidence):
        key = (padron, erp.upper_key(component), erp.upper_key(system))
        marker = (evidence["date"], evidence["work_order"], evidence.get("intervention_id", ""))
        previous = groups[key].get(marker)
        if previous is not None:
            evidence = {
                **previous,
                **evidence,
                "codes": sorted(set(previous["codes"]) | set(evidence["codes"])),
                "source_rows": sorted(set(previous["source_rows"]) | set(evidence["source_rows"])),
                "maintenance_record_ids": sorted(
                    set(previous["maintenance_record_ids"])
                    | set(evidence["maintenance_record_ids"])
                ),
            }
        groups[key][marker] = evidence

    for event in context.historical_events:
        day = erp.as_date(event[0])
        if day is None or day > context.cutoff:
            continue
        codes = sorted({erp.upper_key(c) for c in str(event[3]).split("|") if erp.key(c)})
        source_rows = {
            origin["row"]
            for code in codes
            for origin in context.evidence_rows.get((event[2], event[0], event[1], code), [])
        }
        add(
            event[2],
            event[6],
            event[7],
            {
                "date": day.isoformat(),
                "work_order": erp.key(event[1]) or None,
                "odometer_km": _odometer(event[9]),
                "codes": codes,
                "kind": "erp_evidence",
                "source_rows": sorted(source_rows),
                "maintenance_record_ids": [],
            },
        )
    for change in recorded_changes:
        if change.performed_on > context.cutoff or not change.component:
            continue
        odometer = change.odometer_km
        if odometer is None:
            odometer = next(
                (
                    total
                    for day, _, total in context.km.get(change.padron, [])
                    if day == change.performed_on
                ),
                None,
            )
        add(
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
    for intervention in context.interventions:
        if (
            intervention["condition"] != "new"
            or intervention["performed_on"] > context.cutoff.isoformat()
        ):
            continue
        add(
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
    result = []
    for (padron, component, system), changes in groups.items():
        ordered = sorted(
            changes.values(),
            key=lambda e: (e["date"], e["odometer_km"] or 0, e["work_order"] or ""),
        )
        latest = {code: index for index, event in enumerate(ordered) for code in event["codes"]}
        readings = [r for r in context.km.get(padron, []) if r[0] <= context.cutoff]
        for code, index in latest.items():
            start = ordered[index]
            end = ordered[index + 1] if index + 1 < len(ordered) else None
            issues = []
            if len(start["codes"]) != 1 or code in context.ambiguous_codes:
                issues.append("El cambio no identifica un único código con clasificación resuelta.")
            if end and len(end["codes"]) > 1:
                issues.append("El siguiente cambio contiene varios códigos sin resolver.")
            neighbors = ordered[max(0, index - 1) : index] + ([end] if end else [])
            if any(
                e["date"] == start["date"] and e["odometer_km"] == start["odometer_km"]
                for e in neighbors
            ):
                issues.append("Hay varios cambios el mismo día sin un orden verificable.")
            end_km = end["odometer_km"] if end else _odometer(readings[-1][2]) if readings else None
            if start["odometer_km"] is None or end_km is None:
                issues.append("Falta kilometraje utilizable para calcular el recorrido.")
            elif end_km < start["odometer_km"]:
                issues.append("El kilometraje final es menor que el del cambio.")
            if not end and readings and readings[-1][0] < erp.as_date(start["date"]):
                issues.append("Falta kilometraje hasta la fecha del cambio.")
            result.append(
                {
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
            )
    return result
