"""Progress at the source cutoff, using plan frequencies and shared ERP events.

This is not legacy's projected-life recommendation. No historical-life or
master-frequency fallback is labelled as a family plan; no MP confirms a part.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from operator import itemgetter
from typing import Any

from allin_core import erp_events as erp
from allin_core.component_management import (
    IndependentComponentPolicy,
    resolve_independent_component_frequency,
)
from allin_core.component_tracking import historical_master_rows
from allin_core.maintenance_package import PlannedItem, PlanSourceRow
from allin_core.minimum_change import MINIMUM_FIELD
from allin_core.preventive_status import OdometerReading

PROGRESS_VERSION = "component-progress-v7-tracking"


@dataclass(frozen=True)
class RecordedComponentChange:
    maintenance_record_id: str
    plan_source_row: int
    padron: str
    performed_on: date
    work_order: str
    odometer_km: float | None
    code: str
    component: str
    system: str
    quantity: float | None
    unit: str


@dataclass(frozen=True)
class ComponentContext:
    cutoff: date
    km: dict[str, list[tuple[date, float, float]]]
    latest: dict[tuple[str, str, str], list[Any]]
    exact_frequency: dict[tuple[str, str], float]
    component_frequency: dict[tuple[str, str], float]
    frequency_rows: dict[tuple[str, str], list[int]]
    component_frequency_rows: dict[tuple[str, str], list[int]]
    evidence_rows: dict[tuple[str, str, str, str], list[dict[str, Any]]]
    ambiguous_codes: set[str]
    recorded_exact: dict[tuple[str, str, str, str], RecordedComponentChange]
    recorded_component: dict[tuple[str, str, str], RecordedComponentChange]
    independent_policies: dict[str, IndependentComponentPolicy]
    historical_events: list[list[Any]]
    # Direct net liquid outputs, including small refills; operational events stay unchanged.
    output_interval_events: list[list[Any]] | None = None
    output_interval_quantities: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = field(
        default_factory=dict
    )
    operational_frequencies: dict[str | tuple[str, str], tuple[float | None, str]] = field(
        default_factory=dict
    )
    insufficient_outputs: list[dict[str, Any]] = field(default_factory=list)
    liquid_net_rows: list[dict[str, Any]] = field(default_factory=list)
    interventions: list[dict[str, Any]] = field(default_factory=list)


def cumulative_readings(readings: list[OdometerReading]) -> list[tuple[date, float, float]]:
    total = 0.0
    result = []
    for reading in sorted(readings, key=lambda r: (r.reading_date, r.source_order)):
        if not math.isfinite(reading.distance_km):
            raise ValueError("Recorrido no finito en el historial de kilometraje.")
        total += reading.distance_km
        result.append((reading.reading_date, reading.distance_km, total))
    return result


def _latest_changes(events):
    latest = {}
    for event in events:
        lookup = (event[2], erp.upper_key(event[6]), erp.upper_key(event[7]))
        previous = latest.get(lookup)
        if previous is None or (event[0], event[9], event[1]) > (
            previous[0],
            previous[9],
            previous[1],
        ):
            latest[lookup] = event
    return latest


def apply_change_minimums_to_context(
    baseline, plan_rows, original, effective, sales, fleet, readings
):
    """Rebuild whole affected orders so cancellations and kit expansion stay intact."""
    changed_codes = {
        erp.upper_key(after.values.get("Codigo Producto"))
        for before, after in zip(original, effective, strict=True)
        if before.values.get(MINIMUM_FIELD) != after.values.get(MINIMUM_FIELD)
    }
    affected_orders = {
        (erp.key(row.values.get("Padron")), erp.key(row.values.get("Orden Mantenimiento")))
        for row in sales
        if erp.upper_key(row.values.get("Codigo Producto")) in changed_codes
    }
    if not affected_orders:
        return baseline
    affected_sales = [
        row
        for row in sales
        if (erp.key(row.values.get("Padron")), erp.key(row.values.get("Orden Mantenimiento")))
        in affected_orders
    ]
    updated = build_component_context(
        plan_rows,
        effective,
        affected_sales,
        fleet,
        readings,
        baseline.cutoff,
    )
    events = [
        event for event in baseline.historical_events if (event[2], event[1]) not in affected_orders
    ] + updated.historical_events
    events.sort(key=erp.event_order)
    return replace(
        baseline,
        latest=_latest_changes(events),
        historical_events=events,
        insufficient_outputs=[
            row
            for row in baseline.insufficient_outputs
            if (row["padron"], row["work_order"]) not in affected_orders
        ]
        + updated.insufficient_outputs,
    )


def build_component_context(
    plan_rows: list[PlanSourceRow],
    master_rows: list[PlanSourceRow],
    sales: list[PlanSourceRow],
    fleet: dict[str, list[Any]],
    readings: dict[str, list[OdometerReading]],
    cutoff: date,
    recorded_changes: list[RecordedComponentChange] | None = None,
    independent_policies: list[IndependentComponentPolicy] | None = None,
    output_interval_families: set[tuple[str, str]] | None = None,
    *,
    reconcile=erp.salidas_netas_por_anulacion,
) -> ComponentContext:
    plans = [r.values for r in plan_rows]
    masters = historical_master_rows(r.values for r in master_rows)
    km = {p: cumulative_readings(values) for p, values in readings.items()}
    source_rows: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    cancellation_rows: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    selected = []
    for source in sales:
        row = source.values
        day = erp.as_date(row.get("Fecha Movimiento"))
        if day is None or day > cutoff or erp.key(row.get("Padron")) not in fleet:
            continue
        if not math.isfinite(erp.num(row.get("Cantidad"))):
            raise ValueError(f"Cantidad ERP no finita en fila {source.row_number}.")
        row = {**row, "_source_row": source.row_number}
        selected.append(row)
        if erp.is_anulacion_salida(row):
            cancellation_rows[
                (
                    erp.key(row.get("Padron")),
                    erp.key(row.get("Orden Mantenimiento")),
                    erp.upper_key(row.get("Codigo Producto")),
                )
            ].append(source.row_number)
    net, cancellations = reconcile(selected, fleet)
    insufficient_outputs = []
    events = erp.build_salidas_eventos(
        {"Maestro": masters, "PlanComponentes": plans},
        fleet,
        km,
        net,
        cancellations,
        include_fact_rows=False,
        insufficient_outputs=insufficient_outputs,
    )[2]
    output_interval_events = None
    output_interval_quantities = {}
    liquid_net = []
    if output_interval_families is not None:
        liquid_components = {component for component, _ in output_interval_families}
        liquid_masters = [
            row
            for row in masters
            if erp.upper_key(row.get("Componente Controlado")) in liquid_components
        ]
        liquid_codes = {erp.upper_key(row.get("Codigo Producto")) for row in liquid_masters}
        liquid_rows = [
            row for row in selected if erp.upper_key(row.get("Codigo Producto")) in liquid_codes
        ]
        liquid_net, liquid_cancellations = reconcile(liquid_rows, fleet, separate_units=True)
        # A cancellation without a unit cannot safely reduce a known-unit amount.
        uncertain_units = {
            (
                erp.key(row.get("Padron")),
                erp.key(row.get("Orden Mantenimiento")),
                erp.upper_key(row.get("Codigo Producto")),
            )
            for row in liquid_rows
            if erp.is_anulacion_salida(row)
            and abs(erp.num(row.get("Cantidad"))) > 0.000001
            and not erp.key(row.get("Unidad") or row.get("Unidad Medida"))
        }
        liquid_net = [
            {
                **row,
                "_quantity_issue": "Anulación sin unidad; cantidad neta no confirmada."
                if (row["_padron"], row["_ot"], row["_code"]) in uncertain_units
                else "",
            }
            for row in liquid_net
        ]
        quantity_targets: dict[str, set[tuple[str, str]]] = defaultdict(set)
        for row in liquid_masters:
            if erp.is_active(row.get("Activo en Ficha")):
                quantity_targets[erp.upper_key(row.get("Codigo Producto"))].add(
                    (
                        erp.upper_key(row.get("Componente Controlado")),
                        erp.upper_key(row.get("Sistema")),
                    )
                )
        quantities: dict[tuple[str, str, str, str, str], dict[str, float]] = defaultdict(
            lambda: defaultdict(float)
        )
        uncertain_quantities = set()
        for row in liquid_net:
            padron = row["_padron"]
            family = erp.normalized_family_key(fleet[padron][3])
            for component, system in quantity_targets[row["_code"]]:
                if (component, family) in output_interval_families:
                    event_key = padron, erp.date_text(row["_fecha"]), row["_ot"], component, system
                    unit = erp.upper_key(row.get("Unidad") or row.get("Unidad Medida"))
                    if (padron, row["_ot"], row["_code"]) in uncertain_units:
                        uncertain_quantities.add((event_key, unit))
                    quantities[event_key][unit] += erp.num(row.get("Cantidad"))
        output_interval_quantities = {
            event_key: [
                {
                    "unit": unit,
                    "quantity": quantity,
                    "issue": "Anulación sin unidad; cantidad neta no confirmada."
                    if (event_key, unit) in uncertain_quantities
                    else "",
                }
                for unit, quantity in sorted(units.items())
            ]
            for event_key, units in quantities.items()
        }
        output_interval_events = [
            event
            for event in erp.build_salidas_eventos(
                {"Maestro": liquid_masters, "PlanComponentes": plans},
                fleet,
                km,
                liquid_net,
                liquid_cancellations,
                include_fact_rows=False,
                apply_minimum_quantities=False,
                expand_groups=False,
            )[2]
            if (erp.upper_key(event[6]), erp.normalized_family_key(fleet[event[2]][3]))
            in output_interval_families
        ]
    for row in net:
        p, ot, code = row["_padron"], row["_ot"], row["_code"]
        source_rows[(p, row["_fecha"].isoformat(), ot, code)].append(
            {
                "row": row["_source_row"],
                "cancellation_rows": cancellation_rows.get((p, ot, code), []),
                "unit": erp.key(row.get("Unidad") or row.get("Unidad Medida")),
            }
        )
    # Do not silently skip a newer ambiguous/zero-km event in favour of an older one.
    latest = _latest_changes(events)
    exact, by_component = erp.build_family_component_frequency_lookup(plans, masters)
    frequency_rows: dict[tuple[str, str], list[int]] = defaultdict(list)
    component_frequency_rows: dict[tuple[str, str], list[int]] = defaultdict(list)
    classifications: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for row in masters:
        if erp.is_active(row.get("Activo en Ficha")):
            classifications[erp.upper_key(row.get("Codigo Producto"))].add(
                (erp.upper_key(row.get("Componente Controlado")), erp.upper_key(row.get("Sistema")))
            )
    for source in plan_rows:
        row = source.values
        types = {t.strip() for t in erp.upper_key(row.get("TIPOS_ACTIVIDAD")).split("|")}
        if erp.is_active(row.get("ACTIVO_PLAN")) and "CAMBIO" in types:
            family = erp.normalized_family_key(row.get("FAMILIA"))
            code = erp.upper_key(row.get("CODIGO_PRODUCTO"))
            frequency_rows[(family, code)].append(source.row_number)
            for component, _ in classifications.get(code, set()):
                component_frequency_rows[(family, component)].append(source.row_number)
    recorded_exact = {}
    recorded_component = {}
    for change in recorded_changes or []:
        if change.performed_on > cutoff or not change.component:
            continue
        resolved_odometer = change.odometer_km
        if resolved_odometer is None:
            resolved_odometer = next(
                (
                    total
                    for reading_date, _distance, total in km.get(change.padron, [])
                    if reading_date == change.performed_on
                ),
                None,
            )
        if resolved_odometer is None:
            continue
        resolved_change = replace(change, odometer_km=resolved_odometer)
        base = (
            resolved_change.performed_on,
            resolved_odometer,
            resolved_change.work_order,
            resolved_change.maintenance_record_id,
        )
        exact_key = (
            resolved_change.padron,
            resolved_change.component.upper(),
            resolved_change.system.upper(),
            resolved_change.code.upper(),
        )
        component_key = exact_key[:3]
        current_exact = recorded_exact.get(exact_key)
        current_component = recorded_component.get(component_key)
        if current_exact is None or base > (
            current_exact.performed_on,
            current_exact.odometer_km,
            current_exact.work_order,
            current_exact.maintenance_record_id,
        ):
            recorded_exact[exact_key] = resolved_change
        if current_component is None or base > (
            current_component.performed_on,
            current_component.odometer_km,
            current_component.work_order,
            current_component.maintenance_record_id,
        ):
            recorded_component[component_key] = resolved_change
    return ComponentContext(
        cutoff,
        km,
        latest,
        exact,
        by_component,
        dict(frequency_rows),
        dict(component_frequency_rows),
        dict(source_rows),
        {c for c, targets in classifications.items() if len(targets) > 1},
        recorded_exact,
        recorded_component,
        {policy.component.upper(): policy for policy in independent_policies or []},
        events,
        output_interval_events,
        output_interval_quantities,
        insufficient_outputs=insufficient_outputs,
        liquid_net_rows=liquid_net,
    )


def _merge_vehicle_map(old, new, kept):
    retained = {key: value for key, value in old.items() if key in kept}
    retained.update(new)
    return retained


def _merge_scoped_map(old, new, kept):
    retained = {key: value for key, value in old.items() if key[0] in kept}
    retained.update(new)
    return retained


def _merge_vehicle_rows(old, new, kept, padron_at, *, order=None):
    retained = [row for row in old if padron_at(row) in kept]
    retained.extend(new)
    if order is not None:
        retained.sort(key=order)
    return retained


def _liquid_net_order(row):
    return (
        row["_ot"],
        row["_padron"],
        row["_code"],
        erp.upper_key(row.get("Unidad") or row.get("Unidad Medida")),
        row["_fecha"],
        erp.key(row.get("Descripcion")),
    )


def _merge_interval_events(previous, rebuilt, kept):
    if rebuilt is None:
        return None
    return _merge_vehicle_rows(previous or [], rebuilt, kept, itemgetter(2), order=erp.event_order)


def merge_context_vehicles(previous, rebuilt, kept):
    """Combine disjoint vehicle evidence under the same frozen domain rules."""

    return replace(
        rebuilt,
        km=_merge_vehicle_map(previous.km, rebuilt.km, kept),
        latest=_merge_scoped_map(previous.latest, rebuilt.latest, kept),
        evidence_rows=_merge_scoped_map(previous.evidence_rows, rebuilt.evidence_rows, kept),
        recorded_exact=_merge_scoped_map(previous.recorded_exact, rebuilt.recorded_exact, kept),
        recorded_component=_merge_scoped_map(
            previous.recorded_component, rebuilt.recorded_component, kept
        ),
        historical_events=_merge_vehicle_rows(
            previous.historical_events,
            rebuilt.historical_events,
            kept,
            itemgetter(2),
            order=erp.event_order,
        ),
        output_interval_events=_merge_interval_events(
            previous.output_interval_events, rebuilt.output_interval_events, kept
        ),
        output_interval_quantities=_merge_scoped_map(
            previous.output_interval_quantities,
            rebuilt.output_interval_quantities,
            kept,
        ),
        insufficient_outputs=_merge_vehicle_rows(
            previous.insufficient_outputs, rebuilt.insufficient_outputs, kept, itemgetter("padron")
        ),
        liquid_net_rows=_merge_vehicle_rows(
            previous.liquid_net_rows,
            rebuilt.liquid_net_rows,
            kept,
            itemgetter("_padron"),
            order=_liquid_net_order,
        ),
    )


def _plan_or_independent_frequency(item, family, context, allow_independent):
    frequency, frequency_source = erp.resolve_component_frequency(
        family, item.code, item.component, 0, context.exact_frequency, context.component_frequency
    )
    if frequency or not allow_independent:
        return frequency, frequency_source, ""
    policy = context.independent_policies.get(item.component.upper())
    if not policy:
        return frequency, frequency_source, ""
    frequency, frequency_source = resolve_independent_component_frequency(
        policy, code=item.code, family=family
    )
    return frequency, frequency_source, frequency_source if frequency is None else ""


def _planned_frequency(item, family, padron, context, allow_independent):
    frequency, frequency_source, frequency_issue = _plan_or_independent_frequency(
        item, family, context, allow_independent
    )
    operational = context.operational_frequencies.get(
        (padron, item.code), context.operational_frequencies.get(item.code)
    )
    if operational is not None:
        frequency, frequency_source = operational
        frequency_issue = frequency_source if frequency is None else ""
    frequency = (
        frequency if frequency is not None and math.isfinite(frequency) and frequency > 0 else None
    )
    return frequency, frequency_source, frequency_issue, operational is not None


def _recorded_marker(recorded):
    return recorded.performed_on, recorded.odometer_km, recorded.work_order


def _latest_confirmation(item, component_key, event, context):
    recorded = context.recorded_exact.get((*component_key, item.code.upper()))
    component_recorded = context.recorded_component.get(component_key)
    if component_recorded and (
        recorded is None or _recorded_marker(component_recorded) > _recorded_marker(recorded)
    ):
        recorded = component_recorded
    if recorded and event:
        event_marker = (erp.as_date(event[0]) or date.min, float(event[9]), str(event[1]))
        if event_marker > _recorded_marker(recorded):
            return None
    return recorded


def _initial_progress_issue(item, ambiguous_codes, frequency_issue, event, recorded):
    if not item.component or item.code in ambiguous_codes:
        return "La clasificación de la pieza requiere revisión."
    if frequency_issue:
        return frequency_issue
    if event is None and recorded is None:
        return "Sin último cambio registrado para este componente."
    return ""


def _confirmed_change_evidence(recorded):
    return {
        "date": recorded.performed_on.isoformat(),
        "work_order": recorded.work_order or None,
        "odometer_km": round(recorded.odometer_km, 3),
        "quantity": recorded.quantity,
        "unit": recorded.unit or None,
        "codes": [recorded.code],
        "condition": "Confirmado en Allin",
        "resolution": "Lista de ejecución del MP",
        "source_rows": [],
        "cancellation_rows": [],
        "kind": "app_confirmation",
        "maintenance_record_id": recorded.maintenance_record_id,
        "plan_source_row": recorded.plan_source_row,
    }


def _erp_change_evidence(event, context, padron):
    codes = event[3].split(" | ")
    origins = [
        origin
        for code in codes
        for origin in context.evidence_rows.get((padron, event[0], event[1], code), [])
    ]
    units = {origin["unit"] for origin in origins if origin["unit"]}
    evidence = {
        "date": event[0],
        "work_order": event[1] or None,
        "odometer_km": round(event[9], 3),
        "quantity": round(event[5], 6),
        "unit": next(iter(units)) if len(units) == 1 else None,
        "codes": codes,
        "condition": event[13],
        "resolution": event[14],
        "source_rows": sorted({origin["row"] for origin in origins}),
        "cancellation_rows": sorted({n for origin in origins for n in origin["cancellation_rows"]}),
        "kind": "erp_evidence",
    }
    return evidence


def _change_distance(current, last_date, changed_at, changed_km):
    if current is None or current <= 0 or changed_km <= 0:
        return "El kilometraje del último cambio o del corte no es utilizable.", None
    if changed_km > current:
        return "El kilometraje del corte es menor que el del último cambio.", None
    if last_date and changed_at > last_date:
        return "Falta kilometraje hasta la fecha del último cambio.", None
    return "", round(current - changed_km, 3)


def _erp_change_issue(evidence, ambiguous_codes):
    codes = evidence["codes"]
    if len(codes) > 1 or erp.upper_key(evidence["condition"]) not in {"NUEVO", "REPARADO"}:
        return "El último evento tiene códigos o condición sin resolver."
    if any(code in ambiguous_codes for code in codes):
        return "La clasificación del último evento requiere revisión."
    return ""


def _recorded_progress(recorded, event, reason, current, last_date, context, padron):
    if recorded is not None:
        evidence = _confirmed_change_evidence(recorded)
        if reason:
            return reason, evidence, None
        reason, distance = _change_distance(
            current, last_date, recorded.performed_on, recorded.odometer_km
        )
        return reason, evidence, distance
    if event is None:
        return reason, None, None
    evidence = _erp_change_evidence(event, context, padron)
    reason = reason or _erp_change_issue(evidence, context.ambiguous_codes)
    if reason:
        return reason, evidence, None
    reason, distance = _change_distance(current, last_date, erp.as_date(event[0]), event[9])
    return reason, evidence, distance


def _intervention_after_evidence(context, padron, component_scope, evidence):
    cutoff = context.cutoff.isoformat()
    candidates = (
        row
        for row in context.interventions
        if row["padron"] == padron
        and (row["component"], row["system"]) == component_scope
        and row["performed_on"] <= cutoff
    )
    latest = max(
        candidates,
        key=lambda r: (r["performed_on"], r["odometer_km"], r["updated_at"], r["id"]),
        default=None,
    )
    if latest and (
        evidence is None
        or (latest["performed_on"], latest["odometer_km"])
        >= (str(evidence["date"]), evidence["odometer_km"])
    ):
        return latest
    return None


def _intervention_distance(intervention, item, ambiguous_codes, current, last_date):
    if not item.component or item.code in ambiguous_codes:
        return "La clasificación de la pieza requiere revisión.", None
    if current is None or current <= 0 or intervention["odometer_km"] > current:
        return "Falta kilometraje válido posterior a la intervención.", None
    if last_date and intervention["performed_on"] > last_date.isoformat():
        return "Falta kilometraje hasta la fecha de la intervención.", None
    return "", round(current - intervention["odometer_km"], 3)


def _intervention_evidence(intervention, evidence):
    prior_codes = evidence["codes"] if evidence and intervention["condition"] == "repair" else []
    return {
        "date": intervention["performed_on"],
        "work_order": None,
        "odometer_km": intervention["odometer_km"],
        "quantity": None,
        "unit": None,
        "codes": [intervention["code"]] if intervention["code"] else prior_codes,
        "condition": "Nuevo externo" if intervention["condition"] == "new" else "Reparado",
        "resolution": intervention["campaign_name"] or "Intervención sin salida ERP",
        "source_rows": [],
        "cancellation_rows": [],
        "kind": "manual_intervention",
        "intervention_id": intervention["id"],
        "observation": intervention["notes"],
        "base_frequency_km": float(intervention["base_frequency_km"])
        if intervention.get("base_frequency_km")
        else None,
    }


def _frequency_evidence_rows(context, item, family, frequency_source, operational, evidence):
    family_key = erp.normalized_family_key(family)
    frequency_source_rows = context.frequency_rows.get((family_key, item.code), [])
    if frequency_source == "Plan familiar por componente uniforme":
        frequency_source_rows = sorted(
            set(context.component_frequency_rows.get((family_key, item.component.upper()), []))
        )
    elif (
        frequency_source == "Control independiente"
        or operational
        or (evidence and evidence["kind"] == "manual_intervention")
    ):
        frequency_source_rows = []
    return frequency_source_rows


def _component_position_mismatch(description, activity):
    description, activity = description.upper(), activity.upper()
    front, rear = "DELANTER" in activity, "POSTERIOR" in activity
    if front == rear:
        return False
    if front:
        return bool(re.search(r"\bPOST(?:ERIOR|\.)?\b", description))
    return "DELANTER" in description


def _progress_warnings(item, evidence):
    warnings = list(item.warnings)
    if evidence and evidence["codes"] != [item.code]:
        warnings.append(
            "El último registro corresponde al componente con otro código: "
            + ", ".join(evidence["codes"])
            + ". No confirma que se haya instalado esta referencia del plan."
        )
    if "CAMBIO" in item.activity_types and "INSPECCION" in item.activity_types:
        warnings.append("Actividad mixta: inspección y cambio; revisar qué corresponde a este MP.")
    if _component_position_mismatch(item.description, item.activity):
        warnings.append("Revisar descripción: la posición de la pieza y la actividad no coinciden.")
    return warnings


def _progress_percent(frequency, distance):
    if distance is None or frequency is None:
        return None, None, None, False
    percent = round(distance / frequency * 100, 1)
    remaining = round(frequency - distance, 3)
    return percent, min(100, percent), remaining, remaining < 0


def item_progress(
    item: PlannedItem,
    family: str,
    padron: str,
    context: ComponentContext,
    *,
    allow_independent: bool = False,
) -> dict:
    frequency, frequency_source, frequency_issue, operational = _planned_frequency(
        item, family, padron, context, allow_independent
    )
    reading = next(
        (r for r in reversed(context.km.get(padron, [])) if r[0] <= context.cutoff), None
    )
    last_date, current = (reading[0], reading[2]) if reading else (None, None)
    component = (item.component.upper(), item.system.upper())
    component_key = (padron, *component)
    event = context.latest.get(component_key)
    recorded = _latest_confirmation(item, component_key, event, context)
    reason = _initial_progress_issue(
        item, context.ambiguous_codes, frequency_issue, event, recorded
    )
    reason, evidence, distance = _recorded_progress(
        recorded, event, reason, current, last_date, context, padron
    )
    intervention = _intervention_after_evidence(context, padron, component, evidence)
    if intervention:
        frequency = intervention["life_km"]
        frequency_source = (
            "Reemplazo externo" if intervention["condition"] == "new" else "Reparación registrada"
        )
        reason, distance = _intervention_distance(
            intervention, item, context.ambiguous_codes, current, last_date
        )
        evidence = _intervention_evidence(intervention, evidence)
    percent, bar, remaining, over_plan = _progress_percent(frequency, distance)
    if not frequency and not reason:
        reason = "Sin frecuencia válida en el plan familiar."
    return {
        **asdict(item),
        "warnings": _progress_warnings(item, evidence),
        "progress": {
            "frequency_km": frequency,
            "frequency_source": frequency_source,
            "frequency_source_rows": _frequency_evidence_rows(
                context, item, family, frequency_source, operational, evidence
            ),
            "distance_km": distance,
            "percent": percent,
            "bar_percent": bar,
            "remaining_km": remaining,
            "over_plan": over_plan,
            "distance_label": "Sin registro" if evidence is None and item.component else "Revisar",
            "reason": reason,
            "evidence": evidence,
        },
    }


def enrich_package(package: dict, padron: str, context: ComponentContext) -> dict:
    family = package["family"]
    for group in ("changes", "pending"):
        package[group] = [
            item_progress(PlannedItem(**item), family, padron, context) for item in package[group]
        ]
    rows = [r for r in context.km.get(padron, []) if r[0] <= context.cutoff]
    groups = {}
    for item in package["tasks"]:
        title = " ".join(item["activity"].split())
        # Presentation grouping: identical complete activity/types, separate references.
        key = (title, tuple(item["activity_types"])) if title else (item["source_row"],)
        group = groups.setdefault(
            key,
            {
                "title": title or "Actividad no indicada",
                "references": [],
            },
        )
        group["references"].append(item)
    return {
        **package,
        "inspection_groups": list(groups.values()),
        "progress_version": PROGRESS_VERSION,
        "cutoff_date": context.cutoff.isoformat(),
        "cutoff_odometer_km": round(rows[-1][2], 3) if rows else None,
        "last_reading_date": rows[-1][0].isoformat() if rows else None,
    }
