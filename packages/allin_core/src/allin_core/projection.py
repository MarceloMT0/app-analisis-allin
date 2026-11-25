"""Published next-maintenance dates and demand selected from compatible ERP history."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from allin_core.compatibility import evaluate, normalized
from allin_core.identifiers import normalize_identifier, parse_decimal
from allin_core.liquid_consumption import LITERS_PER_GALLON, gallon_factor
from allin_core.maintenance_package import PlanSourceRow
from allin_core.preventive_status import OdometerReading, PreventiveStatus

PROJECTION_RULES_VERSION = "preventive-projection-v2"
PROJECTION_HORIZON_DAYS = 90
AVERAGE_WINDOW_DAYS = 90
MIN_CONTINUOUS_DAYS = 60
MAX_READING_AGE_DAYS = 7

_COUNT_UNITS = {
    "UN": "UN",
    "UND": "UN",
    "U": "UN",
    "UNIDAD": "UN",
    "UNIDADES": "UN",
    "PZA": "UN",
    "PZAS": "UN",
    "PIEZA": "UN",
    "PIEZAS": "UN",
    "EA": "UN",
}
_BLOCKING_DEMAND_ISSUES = {
    "CODIGO_COMPATIBLE_NO_RESUELTO",
    "COMPONENTE_AMBIGUO",
    "CANTIDAD_NO_VALIDA",
    "UNIDAD_NO_RESUELTA",
    "UNIDAD_NO_CONVERTIBLE",
}


def _recent_projection_distances(ordered, last_date):
    start = last_date - timedelta(days=AVERAGE_WINDOW_DAYS - 1)
    daily: dict[date, float] = defaultdict(float)
    # The first reading is the cumulative baseline, not daily travel.
    for item in ordered[1:]:
        if start <= item.reading_date <= last_date:
            daily[item.reading_date] += float(item.distance_km)
    return daily


def _daily_average(
    readings: list[OdometerReading], cutoff: date
) -> tuple[float | None, date | None, str | None]:
    ordered = sorted(
        (item for item in readings if item.reading_date <= cutoff),
        key=lambda item: (item.reading_date, item.source_order),
    )
    if not ordered:
        return None, None, "SIN_KILOMETRAJE"
    last_date = ordered[-1].reading_date
    if (cutoff - last_date).days > MAX_READING_AGE_DAYS:
        return None, last_date, "KILOMETRAJE_DESACTUALIZADO"
    daily = _recent_projection_distances(ordered, last_date)
    if not daily:
        return None, last_date, "PROMEDIO_INSUFICIENTE"
    span = (max(daily) - min(daily)).days + 1
    if span < MIN_CONTINUOUS_DAYS or len(daily) != span:
        return None, last_date, "PROMEDIO_INSUFICIENTE"
    average = sum(daily.values()) / span
    if not math.isfinite(average) or average <= 0:
        return None, last_date, "PROMEDIO_NO_POSITIVO"
    return average, last_date, None


def _unit_key(value: Any) -> str:
    return " ".join(normalize_identifier(value).upper().split())


def _positive_decimal(quantity):
    try:
        amount = Decimal(str(quantity))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return amount if amount.is_finite() and amount > 0 else None


def _convert_quantity(quantity: Any, source_unit: Any, target_unit: Any):
    """Return quantity, target unit, applied conversion and any unresolved reason."""
    amount = _positive_decimal(quantity)
    if amount is None:
        return None, "", None, "CANTIDAD_NO_VALIDA"
    source = _unit_key(source_unit)
    target = _unit_key(target_unit)
    if not source or not target:
        return None, "", None, "UNIDAD_NO_RESUELTA"
    if source in _COUNT_UNITS and target in _COUNT_UNITS:
        return amount, _COUNT_UNITS[target], None, None
    if source == target:
        return amount, target, None, None
    return _convert_volume(amount, source, target)


def _convert_volume(amount, source, target):
    source_factor = gallon_factor(source)
    target_factor = gallon_factor(target)
    if source_factor is not None and target_factor is not None:
        converted = amount * source_factor / target_factor
        canonical = "GLN" if target_factor == Decimal(1) else "L"
        conversion = f"{source} a {canonical} (1 galón = {LITERS_PER_GALLON} litros)"
        return converted, canonical, conversion, None
    return None, "", None, "UNIDAD_NO_CONVERTIBLE"


def _movement_order(movement):
    """Latest date first; remaining fields provide a stable date-only tie break."""
    return (
        -movement.movement_date.toordinal(),
        normalized(movement.work_order),
        normalized(movement.code),
        normalized(movement.description),
        _unit_key(movement.unit),
        normalized(movement.padron),
    )


def _policy_index(policies):
    result = {}
    for policy in policies:
        code = normalized(policy.get("code"))
        if code:
            result[code] = policy
    return result


def _catalog_matches_scope(item, component, system):
    return (
        item is not None
        and normalized(item.effective_component) == component
        and normalized(item.effective_system) == system
        and item.status in {"correct", "corrected"}
    )


def _potential_replacement(movement, code, cutoff):
    return (
        movement.movement_date <= cutoff
        and math.isfinite(float(movement.quantity))
        and movement.quantity > 0
        and code.endswith(".N")
    )


def _selection_indexes(movements, catalog, cutoff):
    """Index eligible-shaped history once; target compatibility is evaluated later."""
    by_vehicle = defaultdict(list)
    by_fleet = defaultdict(list)
    for movement in movements:
        code = normalized(movement.code)
        component = normalized(movement.component)
        system = normalized(movement.system)
        if not _potential_replacement(movement, code, cutoff) or not component:
            continue
        item = catalog.get(code)
        if (
            item is None
            or not item.is_active
            or not _catalog_matches_scope(item, component, system)
        ):
            continue
        key = (component, system)
        by_vehicle[(movement.padron, *key)].append(movement)
        by_fleet[key].append(movement)
    for group in (*by_vehicle.values(), *by_fleet.values()):
        group.sort(key=_movement_order)
    return by_vehicle, by_fleet


def _compatible_candidate(movement, padron, profile_map, catalog, policies, cache):
    code = normalized(movement.code)
    key = (padron, code)
    if key in cache:
        return cache[key]
    target = profile_map.get(padron)
    item = catalog.get(code)
    policy = policies.get(code)
    if not target or not item or not policy:
        cache[key] = False
        return False
    if normalized(policy.get("component")) != normalized(item.effective_component) or normalized(
        policy.get("system")
    ) != normalized(item.effective_system):
        cache[key] = False
        return False
    result = evaluate(
        target.get("fields", {}),
        policy,
        policy.get("exclusions", []),
    )
    compatible = result["state"] == "compatible"
    cache[key] = compatible
    return compatible


def _latest_compatible(candidates, padron, profile_map, catalog, policies, compatibility_cache):
    for movement in candidates:
        if _compatible_candidate(
            movement, padron, profile_map, catalog, policies, compatibility_cache
        ):
            return movement
    return None


def select_compatible_replacement(
    padron,
    component,
    system,
    by_vehicle,
    by_fleet,
    profiles,
    catalog,
    policies,
    cache,
    resolve_candidate=None,
):
    key = padron, component, system
    local = by_vehicle.get(key, [])
    fleet = by_fleet.get((component, system), [])

    def select():
        candidate = _latest_compatible(local, padron, profiles, catalog, policies, cache)
        if candidate is not None:
            return candidate, "padron"
        candidate = _latest_compatible(fleet, padron, profiles, catalog, policies, cache)
        return candidate, "flota" if candidate is not None else "unresolved"

    if resolve_candidate is not None:
        return resolve_candidate(key, local, fleet, profiles.get(padron, {}), policies, select)
    return select()


def _master_index(master_rows):
    result = defaultdict(list)
    for source in master_rows:
        code = normalized(source.values.get("Codigo Producto"))
        if code:
            result[code].append(source.values)
    return result


def _selected_description(movement, master_rows):
    if movement.description:
        return normalize_identifier(movement.description)
    return next(
        (
            description
            for row in master_rows
            if (description := normalize_identifier(row.get("Descripcion ERP")))
        ),
        "",
    )


def _selected_price(master_rows):
    for row in master_rows:
        price = parse_decimal(row.get("Precio Referencial"))
        if price is None or price <= 0:
            continue
        unit = _unit_key(row.get("Unidad Medida") or row.get("Unidad"))
        if unit:
            return float(price), unit
    return None, ""


def _within_projection_horizon(need, until):
    try:
        projected_date = date.fromisoformat(need["projected_date"])
    except (KeyError, TypeError, ValueError):
        return False
    return projected_date <= until


def _has_resolved_demand(need):
    issues = set(need.get("issues", []))
    return (
        bool(need.get("code"))
        and need.get("quantity") is not None
        and bool(need.get("unit"))
        and not issues & _BLOCKING_DEMAND_ISSUES
    )


def aggregate_projection_needs(needs, cutoff: date, period_days: int = 90):
    """Filter published needs by date, then aggregate only usable code/unit pairs."""
    until = cutoff + timedelta(days=period_days)
    groups = {}
    unresolved = []
    for need in needs:
        if not _within_projection_horizon(need, until):
            continue
        if not _has_resolved_demand(need):
            unresolved.append(need)
            continue
        key = (need["code"], _unit_key(need["unit"]))
        group = groups.setdefault(
            key,
            {
                "code": need["code"],
                "component": need.get("component", ""),
                "description": need.get("description", ""),
                "unit": need["unit"],
                "quantity": Decimal(0),
                "events": 0,
                "buses": set(),
                "known_cost": 0.0,
                "missing_price_events": 0,
                "unresolved_code_events": 0,
                "needs": [],
            },
        )
        group["quantity"] += Decimal(str(need["quantity"]))
        group["events"] += 1
        group["buses"].add(need["padron"])
        group["needs"].append(need["need_id"])
        cost = need.get("estimated_cost")
        if cost is None:
            group["missing_price_events"] += 1
        else:
            group["known_cost"] += float(cost)
    result = []
    for group in groups.values():
        group["quantity"] = float(group["quantity"])
        group["buses"] = len(group["buses"])
        group["known_cost"] = round(group["known_cost"], 2)
        result.append(group)
    return (
        sorted(result, key=lambda item: (-item["events"], item["code"], item["unit"])),
        sorted(
            unresolved, key=lambda item: (item["projected_date"], item["padron"], item["need_id"])
        ),
    )


def _remaining_date(remaining, average, last_date, cutoff):
    try:
        days = math.floor(remaining / average + 0.5)
        return max(cutoff, last_date + timedelta(days=days)), None
    except (OverflowError, ValueError):
        return None, "FECHA_FUERA_DE_RANGO"


def _project_vehicle_schedule(status, readings, cutoff):
    if normalize_identifier(status.operational_status).upper() != "OPERATIVO":
        return None, None, ["BUS_NO_OPERATIVO"]
    if status.target_odometer_km is None or status.remaining_km is None:
        return None, None, [issue.code for issue in status.issues] or ["MP_NO_PROYECTABLE"]
    average, last_date, issue = _daily_average(readings, cutoff)
    if status.remaining_km <= 0:
        return cutoff, average, []
    if issue:
        return None, average, [issue]
    projected, issue = _remaining_date(status.remaining_km, average, last_date, cutoff)
    return projected, average, [issue] if issue else []


def _projection_cost(selected, quantity, unit, price, price_unit):
    if price is None:
        return None, "CODIGO_NUEVO_SIN_PRECIO" if selected else None
    if quantity is None:
        return None, None
    priced_quantity, _, _, issue = _convert_quantity(quantity, unit, price_unit)
    if issue:
        return None, "PRECIO_UNIDAD_NO_VERIFICABLE"
    return round(float(priced_quantity * Decimal(str(price))), 2), None


def _selection_evidence(selected):
    if selected is None:
        return dict(date=None, work_order="", padron="", code="", unit="", description="")
    return dict(
        date=selected.movement_date.isoformat(),
        work_order=selected.work_order,
        padron=selected.padron,
        code=selected.code,
        unit=selected.unit,
        description=selected.description,
    )


def _projection_line(status, projected, item, masters, select):
    component, system = normalized(item.get("component")), normalized(item.get("system"))
    selected, origin = select(status.padron, component, system)
    issues = list(item.get("warnings", []))
    if not component:
        issues.append("COMPONENTE_AMBIGUO")
    if selected is None:
        issues.append("CODIGO_COMPATIBLE_NO_RESUELTO")
    code = selected.code if selected else ""
    selected_master = masters.get(normalized(code), [])
    description = _selected_description(selected, selected_master) if selected else ""
    quantity, costs = _projection_quantity_and_price(item, selected, selected_master, issues)
    return {
        "need_id": f"{status.padron}|{status.next_maintenance_type}|{item.get('source_row', '')}",
        "source_row": item.get("source_row"),
        "padron": status.padron,
        "family": status.family,
        "maintenance_type": status.next_maintenance_type,
        "projected_date": projected.isoformat(),
        "original_code": normalize_identifier(item.get("code")).upper(),
        "code": code,
        "component": item.get("component", ""),
        "system": item.get("system", ""),
        "description": description,
        **quantity,
        "selection_origin": origin,
        "selection_evidence": _selection_evidence(selected),
        "conversion": costs["conversion"],
        "reference_price": costs["reference_price"],
        "price_unit": costs["price_unit"],
        "currency": costs["currency"],
        "estimated_cost": costs["estimated_cost"],
        "issues": list(dict.fromkeys(issues)),
    }


def _projection_quantity_and_price(item, selected, masters, issues):
    source_quantity = item.get("quantity")
    source_unit = item.get("unit") or ""
    target_unit = selected.unit if selected and selected.unit else source_unit
    quantity, unit, conversion, conversion_issue = _convert_quantity(
        source_quantity, source_unit, target_unit
    )
    if conversion_issue:
        issues.append(conversion_issue)
    return (
        {
            "quantity": float(quantity) if quantity is not None else None,
            "unit": unit or normalize_identifier(target_unit),
            "planned_quantity": source_quantity,
            "planned_unit": source_unit,
        },
        {"conversion": conversion, **_projection_price(selected, masters, quantity, unit, issues)},
    )


def _projection_price(selected, masters, quantity, unit, issues):
    price, price_unit = _selected_price(masters) if selected else (None, "")
    cost, issue = _projection_cost(selected, quantity, unit, price, price_unit)
    if issue:
        issues.append(issue)
    return {
        "reference_price": price,
        "price_unit": price_unit,
        "currency": "PEN" if cost is not None else "",
        "estimated_cost": cost,
    }


def _projection_vehicle(status, package, readings, cutoff, horizon_days, masters, select):
    projected, average, issues = _project_vehicle_schedule(status, readings, cutoff)
    if projected is not None and package.get("status") in {
        "no_next_mp",
        "no_family_plan",
        "no_package",
    }:
        issues.append("MP_SIN_PAQUETE_COMPONENTES")
    within_horizon = projected is not None and projected <= cutoff + timedelta(days=horizon_days)
    lines = (
        [
            _projection_line(status, projected, item, masters, select)
            for item in package.get("changes", [])
        ]
        if within_horizon and not issues
        else []
    )
    return {
        "padron": status.padron,
        "family": status.family,
        "preventive_state": status.display_state,
        "maintenance_type": status.next_maintenance_type,
        "target_odometer_km": status.target_odometer_km,
        "remaining_km": status.remaining_km,
        "last_reading_date": status.last_odometer_date.isoformat()
        if status.last_odometer_date
        else None,
        "daily_average_km": round(average, 3) if average is not None else None,
        "projected_date": projected.isoformat() if projected else None,
        "within_horizon": within_horizon,
        "issues": issues,
        "lines": lines,
    }


def _projection_publication(vehicles, needs, cutoff, horizon_days):
    demand, unresolved = aggregate_projection_needs(needs, cutoff, horizon_days)
    periods = {
        str(period): aggregate_projection_needs(needs, cutoff, period) for period in (30, 60, 90)
    }
    return {
        "rules_version": PROJECTION_RULES_VERSION,
        "cutoff_date": cutoff.isoformat(),
        "horizon_days": horizon_days,
        "vehicles": vehicles,
        "demand": demand,
        "needs": needs,
        "unresolved": unresolved,
        "demand_periods": {period: pair[0] for period, pair in periods.items()},
        "unresolved_periods": {period: pair[1] for period, pair in periods.items()},
    }


def build_preventive_projection(
    statuses: list[PreventiveStatus],
    packages: dict[str, dict[str, Any]],
    readings: dict[str, list[OdometerReading]],
    master_rows: list[PlanSourceRow],
    cutoff: date,
    horizon_days: int = PROJECTION_HORIZON_DAYS,
    *,
    movements=(),
    catalog=None,
    technical_profiles=None,
    compatibility_policies=(),
    resolve_candidate=None,
) -> dict[str, Any]:
    """Build immutable next-MP, historically selected product and demand data."""
    catalog = catalog or {}
    technical_profiles = technical_profiles or {}
    by_vehicle, by_fleet = _selection_indexes(movements, catalog, cutoff)
    policies = _policy_index(compatibility_policies)
    masters = _master_index(master_rows)
    compatibility_cache = {}

    def select(padron, component, system):
        return select_compatible_replacement(
            padron,
            component,
            system,
            by_vehicle,
            by_fleet,
            technical_profiles,
            catalog,
            policies,
            compatibility_cache,
            resolve_candidate,
        )

    vehicles = [
        _projection_vehicle(
            status,
            packages.get(status.padron, {}),
            readings.get(status.padron, []),
            cutoff,
            horizon_days,
            masters,
            select,
        )
        for status in statuses
    ]
    needs = [line for vehicle in vehicles for line in vehicle["lines"]]
    return _projection_publication(vehicles, needs, cutoff, horizon_days)
