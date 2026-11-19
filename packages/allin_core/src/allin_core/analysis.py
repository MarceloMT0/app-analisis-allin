"""Normalized, traceable movements used by the Analysis module."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

from allin_core import erp_events as erp
from allin_core.component_tracking import component_scope
from allin_core.identifiers import parse_decimal
from allin_core.maintenance_package import PlanSourceRow

ANALYSIS_RULES_VERSION = "analysis-general-v4-all-net-outputs"
ANALYSIS_COMPONENT_RULES_VERSION = "analysis-component-v2"


@dataclass(frozen=True)
class AnalysisMovement:
    movement_date: date
    movement_month: str
    work_order: str
    padron: str
    family: str
    code: str
    description: str
    quantity: float
    unit: str
    condition: str
    movement_count: int
    component: str
    system: str
    frequency_km: float | None
    reference_price: float | None
    currency: str
    estimated_cost: float | None
    odometer_km: float | None
    site_slices: tuple[dict, ...] = ()


def _optional_number(value: Any) -> float | None:
    if value in (None, ""):
        return None
    number = parse_decimal(value)
    return float(number) if number is not None and number.is_finite() else None


def build_analysis_movements(
    plan_rows: Iterable[PlanSourceRow],
    master_rows: Iterable[PlanSourceRow],
    sales_rows: Iterable[PlanSourceRow],
    fleet: dict[str, list[Any]],
    odometer_history: dict[str, list[tuple[date, float, float]]],
    cutoff: date,
    *,
    reconcile=erp.salidas_netas_por_anulacion,
) -> list[AnalysisMovement]:
    """Build all net ERP movements at a fixed source cutoff.

    Imported rows remain immutable. Classification/frequency overlays must be
    applied to ``plan_rows`` and ``master_rows`` by the caller before this step.
    """

    selected: list[dict[str, Any]] = []
    for source in sales_rows:
        row = source.values
        movement_date = erp.as_date(row.get("Fecha Movimiento"))
        padron = erp.key(row.get("Padron"))
        if movement_date is None or movement_date > cutoff or padron not in fleet:
            continue
        quantity = erp.num(row.get("Cantidad"))
        if not math.isfinite(quantity):
            raise ValueError(f"Cantidad ERP no finita en fila {source.row_number}.")
        selected.append({**row, "_source_row": source.row_number})

    net_movements, _cancellations = reconcile(selected, fleet)
    from allin_core.sites import contributions, net_site_index

    site_index = net_site_index(net_movements)
    master_by_code = defaultdict(list)
    for source in master_rows:
        code = erp.upper_key(source.values.get("Codigo Producto"))
        if code:
            master_by_code[code].append(source.values)
    metadata = {}
    for code, rows in master_by_code.items():
        scopes = {component_scope(row) for row in rows if component_scope(row)[0]}
        component, system = next(iter(scopes)) if len(scopes) == 1 else ("", "")
        frequencies = {
            value
            for row in rows
            if (value := _optional_number(row.get("Frecuencia Km"))) is not None and value > 0
        }
        prices = {
            (value, erp.key(row.get("Moneda")))
            for row in rows
            if (value := _optional_number(row.get("Precio Referencial"))) is not None and value >= 0
        }
        price, currency = next(iter(prices)) if len(prices) == 1 else (None, "")
        metadata[code] = (
            component,
            system,
            next(iter(frequencies)) if len(frequencies) == 1 else None,
            price,
            currency,
        )
    grouped = {}
    for row in net_movements:
        movement_date = erp.as_date(row.get("Fecha Movimiento"))
        if movement_date is None:
            continue
        event_key = (
            movement_date,
            erp.key(row.get("Orden Mantenimiento")),
            erp.key(row.get("Padron")),
            erp.upper_key(row.get("Codigo Producto")),
            erp.key(row.get("Descripcion")),
        )
        group = grouped.setdefault(event_key, {"quantity": 0.0, "movements": 0, "units": set()})
        group["quantity"] += erp.num(row.get("Cantidad"))
        group["movements"] += 1
        group["units"].add(erp.upper_key(row.get("Unidad Medida") or row.get("Unidad")))
    km_lookup = erp.build_km_lookup(odometer_history)
    result: list[AnalysisMovement] = []
    for event_key, group in grouped.items():
        movement_date, work_order, padron, code, description = event_key
        component, system, frequency, price, currency = metadata.get(code, ("", "", None, None, ""))
        units = group["units"]
        unit = next(iter(units)) if len(units) == 1 else ""
        cost = group["quantity"] * price if price is not None else None
        vehicle = fleet[padron]
        result.append(
            AnalysisMovement(
                movement_date=movement_date,
                movement_month=movement_date.strftime("%Y-%m"),
                work_order=work_order,
                padron=padron,
                family=erp.key(vehicle[3]) if len(vehicle) > 3 else "",
                code=code,
                description=description,
                quantity=group["quantity"],
                unit=unit,
                condition=erp.historical_condition_from_code(code),
                movement_count=group["movements"],
                component=component,
                system=system,
                frequency_km=frequency,
                reference_price=price,
                currency=currency,
                estimated_cost=cost,
                odometer_km=_optional_number(erp.km_at_date_fast(km_lookup, padron, movement_date)),
                site_slices=contributions(site_index[event_key], cost),
            )
        )
    return result
