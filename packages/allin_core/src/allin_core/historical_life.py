"""Observed ERP replacement intervals and worker-published historical summaries.

The previous event owns the interval and its condition/code. Completed intervals
are never trimmed against the plan; unresolved events remain boundaries. These
are observed output intervals, not physically confirmed service lifetimes.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from statistics import median
from typing import Any, NamedTuple

from allin_core import erp_events as erp
from allin_core.component_management import (
    IndependentComponentPolicy,
    resolve_independent_component_frequency,
)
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


class HistoricalLifeEvent(NamedTuple):
    source_date: Any
    work_order: Any
    padron: Any
    codes: Any
    description: Any
    component: Any
    system: Any
    odometer: Any
    condition: Any
    resolution: Any


@dataclass(frozen=True)
class HistoricalLifeInputs:
    cutoff: date
    events: list[HistoricalLifeEvent]
    families: dict[str, str]
    policy_types: dict[tuple[str, str], str]
    exact_frequency: dict[tuple[str, str], float]
    component_frequency: dict[tuple[str, str], float]
    independent_policies: dict[str, IndependentComponentPolicy]
    output_quantities: dict[tuple[str, str, str, str, str], list[dict[str, Any]]]
    minimum_intervals: int
    operational_frequencies: dict = field(default_factory=dict)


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
        if not interval.valid or not interval.evidence.get("quantity_applicable"):
            continue
        quantities = interval.evidence.get("start_quantities", [])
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


def prepare_historical_life_inputs(
    context: ComponentContext,
    fleet: dict[str, list[Any]],
    policies: list[OutputQuotaPolicy],
    minimum_intervals: int = MINIMUM_INTERVALS,
) -> HistoricalLifeInputs:
    """Select the data used both to calculate and to identify a reusable publication."""
    families = {padron: erp.normalized_family_key(row[3]) for padron, row in fleet.items()}
    policy_types = {
        (erp.upper_key(p.component), erp.normalized_family_key(p.family)): p.policy_type
        for p in policies
    }
    events = context.historical_events
    if context.output_interval_events is not None:
        events = [
            event
            for event in events
            if policy_types.get((erp.upper_key(event[6]), families[event[2]])) != "liquid"
        ] + context.output_interval_events
    return HistoricalLifeInputs(
        cutoff=context.cutoff,
        events=[
            HistoricalLifeEvent(e[0], e[1], e[2], e[3], e[4], e[6], e[7], e[9], e[13], e[14])
            for e in events
            if erp.as_date(e[0]) is not None
        ],
        families=families,
        policy_types=policy_types,
        exact_frequency=context.exact_frequency,
        component_frequency=context.component_frequency,
        independent_policies=context.independent_policies,
        output_quantities=context.output_interval_quantities,
        minimum_intervals=max(MINIMUM_INTERVALS, minimum_intervals),
        operational_frequencies=context.operational_frequencies,
    )


def build_historical_life(
    context: ComponentContext,
    fleet: dict[str, list[Any]],
    policies: list[OutputQuotaPolicy],
    minimum_intervals: int = MINIMUM_INTERVALS,
) -> tuple[list[HistoricalLifeInterval], list[dict[str, Any]]]:
    return calculate_historical_life(
        prepare_historical_life_inputs(context, fleet, policies, minimum_intervals)
    )


def historical_chain_inputs(identity, events, inputs):
    padron, component, system = identity
    family = inputs.families.get(padron, "")
    policy = inputs.policy_types.get((component, family))
    quantities = {}
    if policy == "liquid":
        for event in events:
            key = padron, erp.key(event.source_date), erp.key(event.work_order), component, system
            if key in inputs.output_quantities:
                quantities[key] = inputs.output_quantities[key]
    return identity, events, family, policy, quantities


def historical_chain_intervals(identity, events, family, policy, quantities):
    padron, component, system = identity
    intervals = []
    events.sort(
        key=lambda e: (erp.as_date(e.source_date), erp.num(e.odometer), erp.key(e.work_order))
    )
    for previous, current in zip(events, events[1:], strict=False):
        start_date = erp.as_date(previous.source_date)
        end_date = erp.as_date(current.source_date)
        start_km, end_km = _km(previous.odometer), _km(current.odometer)
        distance = round(end_km - start_km, 3) if start_km and end_km else None
        condition = erp.upper_key(previous.condition) or "NO RESUELTA"
        codes = [erp.upper_key(c) for c in erp.key(previous.codes).split(" | ") if c]
        issue = ""
        if policy == "installed_units":
            issue = "Varias unidades instaladas; no se identifica la pieza reemplazada."
        elif policy != "liquid" and condition not in {"NUEVO", "REPARADO"}:
            issue = "Condición inicial no resuelta."
        elif start_km is None or end_km is None:
            issue = "Falta kilometraje válido en un extremo del intervalo."
        elif distance is None or distance <= 0:
            issue = "Kilometraje sin avance o con retroceso."
        elif policy != "liquid" and start_date == end_date:
            issue = "Salidas en la misma fecha; no se confirma un intervalo de uso."
        intervals.append(
            HistoricalLifeInterval(
                padron=padron,
                family=family,
                component=component,
                system=system,
                code=codes[0] if len(codes) == 1 else "",
                condition=condition,
                start_date=start_date,
                end_date=end_date,
                start_km=start_km,
                end_km=end_km,
                distance_km=distance,
                valid=not issue,
                issue=issue,
                evidence={
                    "start_work_order": erp.key(previous.work_order),
                    "end_work_order": erp.key(current.work_order),
                    "start_codes": codes,
                    "end_codes": [
                        erp.upper_key(c) for c in erp.key(current.codes).split(" | ") if c
                    ],
                    "start_description": erp.key(previous.description),
                    "end_description": erp.key(current.description),
                    "event_resolution": erp.key(previous.resolution),
                    "quantity_applicable": policy == "liquid",
                    "start_quantities": quantities.get(
                        (
                            padron,
                            erp.key(previous.source_date),
                            erp.key(previous.work_order),
                            component,
                            system,
                        ),
                        [],
                    )
                    if policy == "liquid"
                    else [],
                },
            )
        )
    return intervals


def observation_buckets(intervals):
    """Index each interval by its published family, code and condition scopes."""
    buckets: dict[tuple[str, str, str, str, str], list[HistoricalLifeInterval]] = defaultdict(list)
    for interval in intervals:
        for family, code in _scopes(interval.family, interval.code):
            for condition in {interval.condition, GLOBAL_CONDITION}:
                buckets[(interval.component, interval.system, family, code, condition)].append(
                    interval
                )
    return buckets


def calculate_historical_life(
    inputs: HistoricalLifeInputs,
    *,
    resolve_chains=None,
    resolve_metrics=None,
) -> tuple[list[HistoricalLifeInterval], list[dict[str, Any]]]:
    """Calculate exact statistics from the observed intervals in each published scope."""
    minimum_intervals = inputs.minimum_intervals
    grouped: dict[tuple[str, str, str], list[HistoricalLifeEvent]] = defaultdict(list)
    scope_events: dict[tuple[str, str, str, str, str], set[tuple[str, str, str]]] = defaultdict(set)
    liquid_scopes: set[tuple[str, str, str, str, str]] = set()
    for event in inputs.events:
        padron, component, system = (
            erp.key(event.padron),
            erp.upper_key(event.component),
            erp.upper_key(event.system),
        )
        family = inputs.families.get(padron, "")
        codes = [erp.upper_key(c) for c in erp.key(event.codes).split(" | ") if c]
        code = codes[0] if len(codes) == 1 else ""
        condition = erp.upper_key(event.condition) or "NO RESUELTA"
        grouped[(padron, component, system)].append(event)
        for scope_family, scope_code in _scopes(family, code):
            for scope_condition in {condition, GLOBAL_CONDITION}:
                scope = component, system, scope_family, scope_code, scope_condition
                scope_events[scope].update((family, c, padron) for c in codes)
                if inputs.policy_types.get((component, family)) == "liquid":
                    liquid_scopes.add(scope)

    chains = (
        historical_chain_inputs(identity, events, inputs)
        for identity, events in sorted(grouped.items())
    )
    intervals = (
        resolve_chains(chains)
        if resolve_chains
        else [interval for chain in chains for interval in historical_chain_intervals(*chain)]
    )

    buckets = observation_buckets(intervals)

    snapshots: dict[tuple[str, str], dict[str, Any]] = {}
    frequency_cache: dict[tuple[str, str, str], float | None] = {}
    for scope, reference_codes in sorted(scope_events.items()):
        component, system, family, code, condition = scope
        observations = buckets.get(scope, [])
        references = set()
        for reference_family, reference_code, padron in sorted(reference_codes):
            operational = inputs.operational_frequencies.get(
                (padron, reference_code), inputs.operational_frequencies.get(reference_code)
            )
            if operational is not None:
                references.add((reference_family, reference_code, _km(operational[0])))
                continue
            frequency_key = component, reference_family, reference_code
            if frequency_key not in frequency_cache:
                frequency, _ = erp.resolve_component_frequency(
                    reference_family,
                    reference_code,
                    component,
                    0,
                    inputs.exact_frequency,
                    inputs.component_frequency,
                )
                if not frequency and (policy := inputs.independent_policies.get(component)):
                    frequency, _ = resolve_independent_component_frequency(
                        policy,
                        code=reference_code,
                        family=reference_family,
                    )
                frequency_cache[frequency_key] = _km(frequency)
            references.add((reference_family, reference_code, frequency_cache[frequency_key]))
        known_references = [km for _, _, km in references if km is not None]
        snapshot = snapshots.setdefault(
            (component, system),
            {
                "component": component,
                "system": system,
                "rules_version": HISTORICAL_LIFE_VERSION,
                "condition_rules_version": erp.ERP_CONDITION_VERSION,
                "cutoff_date": inputs.cutoff.isoformat(),
                "minimum_intervals": minimum_intervals,
                "summaries": [],
            },
        )
        metrics = (
            resolve_metrics(scope, observations, minimum_intervals)
            if resolve_metrics
            else observation_metrics(observations, minimum_intervals)
        )
        snapshot["summaries"].append(
            {
                "family": family,
                "code": code,
                "condition": condition,
                "metric_kind": "output_interval" if scope in liquid_scopes else "observed_life",
                **metrics,
                "frequency_min_km": min(known_references) if known_references else None,
                "frequency_max_km": max(known_references) if known_references else None,
                "missing_references": sum(km is None for _, _, km in references),
            }
        )
    return intervals, list(snapshots.values())


def observation_metrics(observations, minimum_intervals):
    """Summarize selected published intervals without changing their boundaries or validity."""
    valid = [i for i in observations if i.valid]
    values = sorted(float(i.distance_km) for i in valid)
    enough = len(values) >= minimum_intervals
    rates, missing = _quantity_rates(observations, minimum_intervals)
    return dict(
        quantity_rates=rates,
        quantity_missing_intervals=missing,
        valid_intervals=len(values),
        excluded_intervals=len(observations) - len(values),
        affected_vehicles=len({i.padron for i in valid}),
        unattributed_intervals=sum(not i.code for i in observations),
        median_km=round(float(median(values)), 3) if enough else None,
        p25_km=_percentile(values, 0.25) if enough else None,
        p75_km=_percentile(values, 0.75) if enough else None,
        minimum_km=values[0] if enough else None,
        maximum_km=values[-1] if enough else None,
    )
