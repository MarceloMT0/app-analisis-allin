"""Observed ERP replacement intervals and worker-published historical summaries.

The previous event owns the interval and its condition/code. Completed intervals
are never trimmed against the plan; unresolved events remain boundaries. These
are observed output intervals, not physically confirmed service lifetimes.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from statistics import median
from typing import Any

from allin_core import erp_events as erp
from allin_core.component_management import resolve_independent_component_frequency
from allin_core.component_progress import ComponentContext
from allin_core.repeated_outputs import OutputQuotaPolicy

HISTORICAL_LIFE_VERSION = "historical-life-v5"
GLOBAL_CONDITION = "GLOBAL"
MINIMUM_INTERVALS = 4
QUANTITY_RATE_DISTANCE_KM = 15000


def historical_minimum_intervals(parameter_rows: list[dict[str, Any]]) -> int:
    values = {erp.upper_key(row.get("Parametro")): row.get("Valor") for row in parameter_rows}
    value = erp.num(values.get("MIN_INTERVALOS_HIST_SELECCION"), MINIMUM_INTERVALS)
    return max(MINIMUM_INTERVALS, int(value)) if math.isfinite(value) else MINIMUM_INTERVALS


@dataclass(frozen=True)
class HistoricalLifeInterval:
    padron: str
    family: str
    component: str
    system: str
    code: str
    condition: str
    start_date: date
    end_date: date
    start_km: float | None
    end_km: float | None
    distance_km: float | None
    valid: bool
    issue: str
    evidence: dict[str, Any]


def _km(value: Any) -> float | None:
    result = erp.num(value)
    return result if math.isfinite(result) and result > 0 else None


def _scopes(family: str, code: str) -> set[tuple[str, str]]:
    return {(family, code), (family, ""), ("", code), ("", "")}


def _percentile(values: list[float], fraction: float) -> float:
    position = (len(values) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    return round(values[lower] + (values[upper] - values[lower]) * (position - lower), 3)


def _quantity_rates(
    observations: list[HistoricalLifeInterval], minimum_intervals: int
) -> tuple[list[dict[str, Any]], int]:
    """Ratio of totals on matched closed intervals, per original unit, never mean of rates."""
    by_unit: dict[str, list[tuple[HistoricalLifeInterval, float]]] = defaultdict(list)
    missing = 0
    for interval in observations:
        if not interval.valid or not interval.evidence["quantity_applicable"]:
            continue
        quantities = interval.evidence["start_quantities"]
        incomplete = not quantities
        for item in quantities:
            quantity = erp.num(item["quantity"])
            unit = item["unit"]
            if not unit or not math.isfinite(quantity) or quantity <= 0 or item.get("issue"):
                incomplete = True
                continue
            by_unit[unit].append((interval, quantity))
        missing += incomplete
    rates = []
    for unit, samples in sorted(by_unit.items()):
        total_quantity = math.fsum(quantity for _, quantity in samples)
        total_distance = math.fsum(interval.distance_km for interval, _ in samples)
        rates.append(
            {
                "unit": unit,
                "total_quantity": round(total_quantity, 6),
                "total_distance_km": round(total_distance, 3),
                "intervals": len(samples),
                "affected_vehicles": len({interval.padron for interval, _ in samples}),
                "rate_per_15000_km": round(
                    total_quantity / total_distance * QUANTITY_RATE_DISTANCE_KM, 6
                )
                if len(samples) >= minimum_intervals
                else None,
            }
        )
    return rates, missing


def build_historical_life(
    context: ComponentContext,
    fleet: dict[str, list[Any]],
    policies: list[OutputQuotaPolicy],
    minimum_intervals: int = MINIMUM_INTERVALS,
) -> tuple[list[HistoricalLifeInterval], list[dict[str, Any]]]:
    """Build once in the worker; API only selects scopes and pages evidence.

    Summaries contain exact medians for global/family/code/family+code scopes,
    each split by starting condition, plus a global condition. No medians of
    medians, code attribution to mixed events, or implicit family fallback.
    """
    minimum_intervals = max(MINIMUM_INTERVALS, minimum_intervals)
    grouped: dict[tuple[str, str, str], list[list[Any]]] = defaultdict(list)
    policy_types = {
        (erp.upper_key(p.component), erp.normalized_family_key(p.family)): p.policy_type
        for p in policies
    }
    scope_events: dict[tuple[str, str, str, str, str], set[tuple[str, str]]] = defaultdict(set)
    liquid_scopes: set[tuple[str, str, str, str, str]] = set()
    events = context.historical_events
    if context.output_interval_events is not None:
        events = [
            event
            for event in events
            if policy_types.get(
                (erp.upper_key(event[6]), erp.normalized_family_key(fleet[event[2]][3]))
            )
            != "liquid"
        ] + context.output_interval_events
    for event in events:
        if erp.as_date(event[0]) is None:
            continue
        padron, component, system = (
            erp.key(event[2]),
            erp.upper_key(event[6]),
            erp.upper_key(event[7]),
        )
        family = erp.normalized_family_key(fleet.get(padron, ["", "", "", ""])[3])
        codes = [erp.upper_key(c) for c in erp.key(event[3]).split(" | ") if c]
        code = codes[0] if len(codes) == 1 else ""
        condition = erp.upper_key(event[13]) or "NO RESUELTA"
        grouped[(padron, component, system)].append(event)
        for scope_family, scope_code in _scopes(family, code):
            for scope_condition in {condition, GLOBAL_CONDITION}:
                scope = component, system, scope_family, scope_code, scope_condition
                scope_events[scope].update((family, c) for c in codes)
                if policy_types.get((component, family)) == "liquid":
                    liquid_scopes.add(scope)

    intervals: list[HistoricalLifeInterval] = []
    for (padron, component, system), events in sorted(grouped.items()):
        events.sort(key=lambda e: (erp.as_date(e[0]), erp.num(e[9]), erp.key(e[1])))
        family = erp.normalized_family_key(fleet.get(padron, ["", "", "", ""])[3])
        for previous, current in zip(events, events[1:], strict=False):
            start_km, end_km = _km(previous[9]), _km(current[9])
            distance = round(end_km - start_km, 3) if start_km and end_km else None
            condition = erp.upper_key(previous[13]) or "NO RESUELTA"
            codes = [erp.upper_key(c) for c in erp.key(previous[3]).split(" | ") if c]
            issue = ""
            policy = policy_types.get((component, family))
            if policy == "installed_units":
                issue = "Varias unidades instaladas; no se identifica la pieza reemplazada."
            elif policy != "liquid" and condition not in {"NUEVO", "REPARADO"}:
                issue = "Condición inicial no resuelta."
            elif start_km is None or end_km is None:
                issue = "Falta kilometraje válido en un extremo del intervalo."
            elif distance is None or distance <= 0:
                issue = "Kilometraje sin avance o con retroceso."
            elif policy != "liquid" and erp.as_date(previous[0]) == erp.as_date(current[0]):
                issue = "Salidas en la misma fecha; no se confirma un intervalo de uso."
            intervals.append(
                HistoricalLifeInterval(
                    padron=padron,
                    family=family,
                    component=component,
                    system=system,
                    code=codes[0] if len(codes) == 1 else "",
                    condition=condition,
                    start_date=erp.as_date(previous[0]),
                    end_date=erp.as_date(current[0]),
                    start_km=start_km,
                    end_km=end_km,
                    distance_km=distance,
                    valid=not issue,
                    issue=issue,
                    evidence={
                        "start_work_order": erp.key(previous[1]),
                        "end_work_order": erp.key(current[1]),
                        "start_codes": codes,
                        "end_codes": [
                            erp.upper_key(c) for c in erp.key(current[3]).split(" | ") if c
                        ],
                        "start_description": erp.key(previous[4]),
                        "end_description": erp.key(current[4]),
                        "event_resolution": erp.key(previous[14]),
                        "quantity_applicable": policy == "liquid",
                        "start_quantities": context.output_interval_quantities.get(
                            (padron, erp.key(previous[0]), erp.key(previous[1]), component, system),
                            [],
                        )
                        if policy == "liquid"
                        else [],
                    },
                )
            )

    buckets: dict[tuple[str, str, str, str, str], list[HistoricalLifeInterval]] = defaultdict(list)
    for interval in intervals:
        for family, code in _scopes(interval.family, interval.code):
            for condition in {interval.condition, GLOBAL_CONDITION}:
                buckets[(interval.component, interval.system, family, code, condition)].append(
                    interval
                )

    snapshots: dict[tuple[str, str], dict[str, Any]] = {}
    frequency_cache: dict[tuple[str, str, str], float | None] = {}
    for scope, reference_codes in sorted(scope_events.items()):
        component, system, family, code, condition = scope
        observations = buckets.get(scope, [])
        valid = [i for i in observations if i.valid]
        values = sorted(i.distance_km for i in valid)
        references = []
        for reference_family, reference_code in sorted(reference_codes):
            frequency_key = component, reference_family, reference_code
            if frequency_key not in frequency_cache:
                frequency, _ = erp.resolve_component_frequency(
                    reference_family,
                    reference_code,
                    component,
                    0,
                    context.exact_frequency,
                    context.component_frequency,
                )
                if not frequency and (policy := context.independent_policies.get(component)):
                    frequency, _ = resolve_independent_component_frequency(
                        policy,
                        code=reference_code,
                        family=reference_family,
                    )
                frequency_cache[frequency_key] = _km(frequency)
            references.append(frequency_cache[frequency_key])
        known_references = [r for r in references if r is not None]
        enough = len(values) >= minimum_intervals
        quantity_rates, quantity_missing_intervals = _quantity_rates(
            observations, minimum_intervals
        )
        snapshot = snapshots.setdefault(
            (component, system),
            {
                "component": component,
                "system": system,
                "rules_version": HISTORICAL_LIFE_VERSION,
                "condition_rules_version": erp.ERP_CONDITION_VERSION,
                "cutoff_date": context.cutoff.isoformat(),
                "minimum_intervals": minimum_intervals,
                "summaries": [],
            },
        )
        snapshot["summaries"].append(
            {
                "family": family,
                "code": code,
                "condition": condition,
                "metric_kind": "output_interval" if scope in liquid_scopes else "observed_life",
                "quantity_rates": quantity_rates,
                "quantity_missing_intervals": quantity_missing_intervals,
                "valid_intervals": len(values),
                "excluded_intervals": len(observations) - len(values),
                "affected_vehicles": len({i.padron for i in valid}),
                "unattributed_intervals": sum(not i.code for i in observations),
                "median_km": round(float(median(values)), 3) if enough else None,
                "p25_km": _percentile(values, 0.25) if enough else None,
                "p75_km": _percentile(values, 0.75) if enough else None,
                "minimum_km": values[0] if enough else None,
                "maximum_km": values[-1] if enough else None,
                "frequency_min_km": min(known_references) if known_references else None,
                "frequency_max_km": max(known_references) if known_references else None,
                "missing_references": sum(r is None for r in references),
            }
        )
    return intervals, list(snapshots.values())
