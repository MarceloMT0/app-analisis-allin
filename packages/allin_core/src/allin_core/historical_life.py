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
from itertools import pairwise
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


def _usable_interval_quantity(item):
    quantity = erp.num(item["quantity"])
    if not item["unit"] or not math.isfinite(quantity) or quantity <= 0 or item.get("issue"):
        return None
    return quantity


def _interval_quantity_samples(observations):
    by_unit = defaultdict(list)
    missing = 0
    for interval in observations:
        if not interval.valid or not interval.evidence.get("quantity_applicable"):
            continue
        quantities = interval.evidence.get("start_quantities", [])
        incomplete = not quantities
        for item in quantities:
            quantity = _usable_interval_quantity(item)
            if quantity is None:
                incomplete = True
            else:
                by_unit[item["unit"]].append((interval, quantity))
        missing += incomplete
    return by_unit, missing


def _quantity_rate(unit, samples, minimum_intervals):
    total_quantity = math.fsum(quantity for _, quantity in samples)
    total_distance = math.fsum(interval.distance_km for interval, _ in samples)
    return {
        "unit": unit,
        "total_quantity": round(total_quantity, 6),
        "total_distance_km": round(total_distance, 3),
        "intervals": len(samples),
        "affected_vehicles": len({interval.padron for interval, _ in samples}),
        "rate_per_15000_km": round(total_quantity / total_distance * QUANTITY_RATE_DISTANCE_KM, 6)
        if len(samples) >= minimum_intervals
        else None,
    }


def _quantity_rates(
    observations: list[HistoricalLifeInterval], minimum_intervals: int
) -> tuple[list[dict[str, Any]], int]:
    """Ratio of totals on matched closed intervals, per original unit."""
    by_unit, missing = _interval_quantity_samples(observations)
    return [
        _quantity_rate(unit, rows, minimum_intervals) for unit, rows in sorted(by_unit.items())
    ], missing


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


def _historical_codes(raw):
    return [erp.upper_key(code) for code in erp.key(raw).split(" | ") if code]


def _historical_condition(raw):
    return erp.upper_key(raw) or "NO RESUELTA"


class _ChainPoint(NamedTuple):
    event: HistoricalLifeEvent
    day: date
    km: float | None
    codes: list[str]


def _chain_point(event):
    return _ChainPoint(
        event, erp.as_date(event.source_date), _km(event.odometer), _historical_codes(event.codes)
    )


def _chain_order(event):
    return erp.as_date(event.source_date), erp.num(event.odometer), erp.key(event.work_order)


def _policy_interval_issue(policy, initial_condition):
    if policy == "installed_units":
        return "Varias unidades instaladas; no se identifica la pieza reemplazada."
    if policy != "liquid" and initial_condition not in {"NUEVO", "REPARADO"}:
        return "Condición inicial no resuelta."
    return ""


def _interval_issue(start, end, distance, policy, condition):
    if issue := _policy_interval_issue(policy, condition):
        return issue
    if start.km is None or end.km is None:
        return "Falta kilometraje válido en un extremo del intervalo."
    if distance is None or distance <= 0:
        return "Kilometraje sin avance o con retroceso."
    if policy != "liquid" and start.day == end.day:
        return "Salidas en la misma fecha; no se confirma un intervalo de uso."
    return ""


def _life_interval_evidence(identity, start, end, policy, quantities):
    padron, component, system = identity
    previous, current = start.event, end.event
    applicable = policy == "liquid"
    work_order = erp.key(previous.work_order)
    return {
        "start_work_order": work_order,
        "end_work_order": erp.key(current.work_order),
        "start_codes": start.codes.copy(),
        "end_codes": end.codes.copy(),
        "start_description": erp.key(previous.description),
        "end_description": erp.key(current.description),
        "event_resolution": erp.key(previous.resolution),
        "quantity_applicable": applicable,
        "start_quantities": quantities.get(
            (padron, erp.key(previous.source_date), work_order, component, system), []
        )
        if applicable
        else [],
    }


def _life_interval(identity, family, previous, current, policy, quantities):
    padron, component, system = identity
    distance = round(current.km - previous.km, 3) if previous.km and current.km else None
    condition = _historical_condition(previous.event.condition)
    issue = _interval_issue(previous, current, distance, policy, condition)
    return HistoricalLifeInterval(
        padron=padron,
        family=family,
        component=component,
        system=system,
        code=previous.codes[0] if len(previous.codes) == 1 else "",
        condition=condition,
        start_date=previous.day,
        end_date=current.day,
        start_km=previous.km,
        end_km=current.km,
        distance_km=distance,
        valid=not issue,
        issue=issue,
        evidence=_life_interval_evidence(identity, previous, current, policy, quantities),
    )


def historical_chain_intervals(identity, events, family, policy, quantities):
    events.sort(key=_chain_order)
    return [
        _life_interval(identity, family, earlier, later, policy, quantities)
        for earlier, later in pairwise(map(_chain_point, events))
    ]


def _published_scopes(component, system, family, code, condition):
    for scope_family, scope_code in _scopes(family, code):
        for scope_condition in {condition, GLOBAL_CONDITION}:
            yield component, system, scope_family, scope_code, scope_condition


def observation_buckets(intervals):
    """Index each interval by its published family, code and condition scopes."""
    buckets = defaultdict(list)
    for interval in intervals:
        for scope in _published_scopes(
            interval.component, interval.system, interval.family, interval.code, interval.condition
        ):
            buckets[scope].append(interval)
    return buckets


def _historical_event_groups(inputs):
    grouped = defaultdict(list)
    scope_events = defaultdict(set)
    liquid_scopes = set()
    for event in inputs.events:
        padron, component, system = (
            erp.key(event.padron),
            erp.upper_key(event.component),
            erp.upper_key(event.system),
        )
        family = inputs.families.get(padron, "")
        codes = _historical_codes(event.codes)
        code = codes[0] if len(codes) == 1 else ""
        condition = _historical_condition(event.condition)
        grouped[(padron, component, system)].append(event)
        references = [(family, source_code, padron) for source_code in codes]
        is_liquid = inputs.policy_types.get((component, family)) == "liquid"
        for scope in _published_scopes(component, system, family, code, condition):
            scope_events[scope].update(references)
            if is_liquid:
                liquid_scopes.add(scope)
    return grouped, scope_events, liquid_scopes


def _life_reference_frequency(inputs, component, family, code, padron, fallback_cache):
    frequencies = inputs.operational_frequencies
    operational = frequencies.get((padron, code), frequencies.get(code))
    if operational is not None:
        return _km(operational[0])
    key = component, family, code
    if key not in fallback_cache:
        frequency, _ = erp.resolve_component_frequency(
            family, code, component, 0, inputs.exact_frequency, inputs.component_frequency
        )
        if not frequency and (policy := inputs.independent_policies.get(component)):
            frequency, _ = resolve_independent_component_frequency(policy, code=code, family=family)
        fallback_cache[key] = _km(frequency)
    return fallback_cache[key]


def _life_snapshot(inputs, key, snapshots):
    if key not in snapshots:
        component, system = key
        snapshots[key] = {
            "component": component,
            "system": system,
            "rules_version": HISTORICAL_LIFE_VERSION,
            "condition_rules_version": erp.ERP_CONDITION_VERSION,
            "cutoff_date": inputs.cutoff.isoformat(),
            "minimum_intervals": inputs.minimum_intervals,
            "summaries": [],
        }
    return snapshots[key]


def _scope_reference_details(inputs, component, reference_codes, cache):
    references = {
        (family, code, _life_reference_frequency(inputs, component, family, code, padron, cache))
        for family, code, padron in sorted(reference_codes)
    }
    known = [km for _, _, km in references if km is not None]
    return {
        "frequency_min_km": min(known, default=None),
        "frequency_max_km": max(known, default=None),
        "missing_references": sum(km is None for _, _, km in references),
    }


def _life_summaries(inputs, scopes, liquid_scopes, buckets, resolve_metrics):
    snapshots, frequency_cache = {}, {}
    for scope, reference_codes in sorted(scopes.items()):
        component, system, family, code, condition = scope
        references = _scope_reference_details(inputs, component, reference_codes, frequency_cache)
        snapshot = _life_snapshot(inputs, (component, system), snapshots)
        observations = buckets.get(scope, [])
        metrics = (
            resolve_metrics(scope, observations, inputs.minimum_intervals)
            if resolve_metrics
            else observation_metrics(observations, inputs.minimum_intervals)
        )
        snapshot["summaries"].append(
            {
                "family": family,
                "code": code,
                "condition": condition,
                "metric_kind": "output_interval" if scope in liquid_scopes else "observed_life",
                **metrics,
                **references,
            }
        )
    return list(snapshots.values())


def calculate_historical_life(
    inputs: HistoricalLifeInputs,
    *,
    resolve_chains=None,
    resolve_metrics=None,
) -> tuple[list[HistoricalLifeInterval], list[dict[str, Any]]]:
    """Calculate exact statistics from the observed intervals in each published scope."""
    grouped, scopes, liquid_scopes = _historical_event_groups(inputs)
    chains = (
        historical_chain_inputs(identity, events, inputs)
        for identity, events in sorted(grouped.items())
    )
    intervals = (
        resolve_chains(chains)
        if resolve_chains
        else [interval for chain in chains for interval in historical_chain_intervals(*chain)]
    )
    return intervals, _life_summaries(
        inputs, scopes, liquid_scopes, observation_buckets(intervals), resolve_metrics
    )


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
