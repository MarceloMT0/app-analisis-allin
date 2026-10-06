"""First preventive projection: one real next MP and its planned demand."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from allin_core.identifiers import normalize_identifier, parse_decimal
from allin_core.maintenance_package import PlanSourceRow
from allin_core.preventive_status import OdometerReading, PreventiveStatus

PROJECTION_RULES_VERSION = "preventive-projection-v1"
PROJECTION_HORIZON_DAYS = 90
AVERAGE_WINDOW_DAYS = 90
MIN_CONTINUOUS_DAYS = 60
MAX_READING_AGE_DAYS = 7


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
    start = last_date - timedelta(days=AVERAGE_WINDOW_DAYS - 1)
    daily: dict[date, float] = defaultdict(float)
    # The first reading is the cumulative baseline, not daily travel.
    for item in ordered[1:]:
        if start <= item.reading_date <= last_date:
            daily[item.reading_date] += float(item.distance_km)
    if not daily:
        return None, last_date, "PROMEDIO_INSUFICIENTE"
    span = (max(daily) - min(daily)).days + 1
    if span < MIN_CONTINUOUS_DAYS or len(daily) != span:
        return None, last_date, "PROMEDIO_INSUFICIENTE"
    average = sum(daily.values()) / span
    if not math.isfinite(average) or average <= 0:
        return None, last_date, "PROMEDIO_NO_POSITIVO"
    return average, last_date, None


def _new_code(original: str, master: dict[str, list[dict[str, Any]]]) -> tuple[str, str | None]:
    code = normalize_identifier(original).upper()
    candidate = code[:-2] + ".N" if code.endswith(".R") else code
    if not candidate.endswith(".N") or candidate not in master:
        return "", "CODIGO_NUEVO_NO_RESUELTO"
    meanings = {
        (
            normalize_identifier(row.get("Componente Controlado")).upper(),
            normalize_identifier(row.get("Sistema")).upper(),
        )
        for row in master[candidate]
    }
    if len(meanings) > 1:
        return "", "CODIGO_MAESTRO_AMBIGUO"
    return candidate, None


def build_preventive_projection(
    statuses: list[PreventiveStatus],
    packages: dict[str, dict[str, Any]],
    readings: dict[str, list[OdometerReading]],
    master_rows: list[PlanSourceRow],
    cutoff: date,
    horizon_days: int = PROJECTION_HORIZON_DAYS,
) -> dict[str, Any]:
    """Build a typed, published snapshot; API and React only filter or present it."""
    master: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for source in master_rows:
        code = normalize_identifier(source.values.get("Codigo Producto")).upper()
        if code:
            master[code].append(source.values)
    vehicles: list[dict[str, Any]] = []
    demand: dict[tuple[str, str], dict[str, Any]] = {}
    for status in statuses:
        issues: list[str] = []
        projected_date: date | None = None
        average: float | None = None
        if normalize_identifier(status.operational_status).upper() != "OPERATIVO":
            issues.append("BUS_NO_OPERATIVO")
        elif status.target_odometer_km is None or status.remaining_km is None:
            issues.extend(issue.code for issue in status.issues)
            if not issues:
                issues.append("MP_NO_PROYECTABLE")
        else:
            average, last_date, average_issue = _daily_average(
                readings.get(status.padron, []), cutoff
            )
            if status.remaining_km <= 0:
                projected_date = cutoff
            elif average_issue:
                issues.append(average_issue)
            elif average is not None and last_date is not None:
                days = math.floor(status.remaining_km / average + 0.5)
                try:
                    projected_date = max(cutoff, last_date + timedelta(days=days))
                except OverflowError:
                    issues.append("FECHA_FUERA_DE_RANGO")
        package = packages.get(status.padron, {})
        if projected_date is not None and package.get("status") in {
            "no_next_mp",
            "no_family_plan",
            "no_package",
        }:
            issues.append("MP_SIN_PAQUETE_COMPONENTES")
        within_horizon = projected_date is not None and projected_date <= cutoff + timedelta(
            days=horizon_days
        )
        lines: list[dict[str, Any]] = []
        if within_horizon and not issues:
            for item in package.get("changes", []):
                original = normalize_identifier(item.get("code")).upper()
                code, code_issue = _new_code(original, master)
                quantity = item.get("quantity")
                row_issues = list(item.get("warnings", []))
                if code_issue:
                    row_issues.append(code_issue)
                if quantity is None or quantity <= 0:
                    row_issues.append("CANTIDAD_NO_VALIDA")
                price = None
                if code:
                    prices = [
                        float(value)
                        for row in master[code]
                        if (value := parse_decimal(row.get("Precio Referencial"))) is not None
                        and value > 0
                    ]
                    if prices:
                        price = prices[0]
                    else:
                        row_issues.append("CODIGO_NUEVO_SIN_PRECIO")
                cost = (
                    round(quantity * price, 2)
                    if price is not None and quantity and quantity > 0
                    else None
                )
                line = {
                    "padron": status.padron,
                    "family": status.family,
                    "maintenance_type": status.next_maintenance_type,
                    "projected_date": projected_date.isoformat(),
                    "original_code": original,
                    "code": code,
                    "component": item.get("component", ""),
                    "system": item.get("system", ""),
                    "description": item.get("description", ""),
                    "quantity": quantity,
                    "unit": item.get("unit", ""),
                    "reference_price": price,
                    "currency": "PEN" if price is not None else "",
                    "estimated_cost": cost,
                    "issues": row_issues,
                }
                lines.append(line)
                if original and quantity is not None and quantity > 0:
                    demand_code = code or original
                    key = (demand_code, line["unit"])
                    group = demand.setdefault(
                        key,
                        {
                            "code": demand_code,
                            "component": line["component"],
                            "unit": line["unit"],
                            "quantity": 0.0,
                            "events": 0,
                            "known_cost": 0.0,
                            "missing_price_events": 0,
                            "unresolved_code_events": 0,
                        },
                    )
                    group["quantity"] += quantity
                    group["events"] += 1
                    if not code:
                        group["unresolved_code_events"] += 1
                    if cost is None:
                        group["missing_price_events"] += 1
                    else:
                        group["known_cost"] += cost
        vehicles.append(
            {
                "padron": status.padron,
                "family": status.family,
                "maintenance_type": status.next_maintenance_type,
                "target_odometer_km": status.target_odometer_km,
                "remaining_km": status.remaining_km,
                "last_reading_date": status.last_odometer_date.isoformat()
                if status.last_odometer_date
                else None,
                "daily_average_km": round(average, 3) if average is not None else None,
                "projected_date": projected_date.isoformat() if projected_date else None,
                "within_horizon": within_horizon,
                "issues": issues,
                "lines": lines,
            }
        )
    return {
        "rules_version": PROJECTION_RULES_VERSION,
        "cutoff_date": cutoff.isoformat(),
        "horizon_days": horizon_days,
        "vehicles": vehicles,
        "demand": sorted(demand.values(), key=lambda item: (-item["events"], item["code"])),
    }
