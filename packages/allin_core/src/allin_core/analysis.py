"""Normalized, traceable movements used by the Analysis module."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

from allin_core import erp_events as erp
from allin_core.component_tracking import component_scope
from allin_core.identifiers import parse_finite_float
from allin_core.maintenance_package import PlanSourceRow
from allin_core.sites import contributions, event_key, site_key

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


def _unique_value(values, default):
    return next(iter(values)) if len(values) == 1 else default


def _master_metadata(rows):
    scopes = {scope for row in rows if (scope := component_scope(row))[0]}
    component, system = _unique_value(scopes, ("", ""))
    frequencies = {
        value
        for row in rows
        if (value := parse_finite_float(row.get("Frecuencia Km"))) is not None and value > 0
    }
    prices = {
        (value, erp.key(row.get("Moneda")))
        for row in rows
        if (value := parse_finite_float(row.get("Precio Referencial"))) is not None and value >= 0
    }
    price, currency = _unique_value(prices, (None, ""))
    return component, system, _unique_value(frequencies, None), price, currency


def _analysis_metadata(master_rows):
    by_code = defaultdict(list)
    for source in master_rows:
        code = erp.upper_key(source.values.get("Codigo Producto"))
        if code:
            by_code[code].append(source.values)
    return {code: _master_metadata(rows) for code, rows in by_code.items()}


def _analysis_groups(net):
    grouped = {}
    for row in net:
        key = event_key(
            row.get("Fecha Movimiento"),
            row.get("Orden Mantenimiento"),
            row.get("Padron"),
            row.get("Codigo Producto"),
            row.get("Descripcion"),
        )
        if key[0] is None:
            continue
        group = grouped.get(key)
        if group is None:
            group = grouped[key] = {
                "quantity": 0.0,
                "movements": 0,
                "units": set(),
                "sites": defaultdict(list),
            }
        group["quantity"] += erp.num(row.get("Cantidad"))
        group["movements"] += 1
        group["units"].add(erp.upper_key(row.get("Unidad Medida") or row.get("Unidad")))
        group["sites"][site_key(row.get("Sede"))].append(row)
    return grouped


def _analysis_movement(key, group, fleet, metadata, km_lookup):
    movement_date, work_order, padron, code, description = key
    component, system, frequency, price, currency = metadata.get(code, ("", "", None, None, ""))
    cost = group["quantity"] * price if price is not None else None
    vehicle = fleet[padron]
    return AnalysisMovement(
        movement_date=movement_date,
        movement_month=movement_date.strftime("%Y-%m"),
        work_order=work_order,
        padron=padron,
        family=erp.key(vehicle[3]) if len(vehicle) > 3 else "",
        code=code,
        description=description,
        quantity=group["quantity"],
        unit=_unique_value(group["units"], ""),
        condition=erp.historical_condition_from_code(code),
        movement_count=group["movements"],
        component=component,
        system=system,
        frequency_km=frequency,
        reference_price=price,
        currency=currency,
        estimated_cost=cost,
        odometer_km=parse_finite_float(erp.km_at_date_fast(km_lookup, padron, movement_date)),
        site_slices=contributions(group["sites"], cost),
    )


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
    """Build all net ERP movements at a fixed source cutoff."""
    selected = list(erp.source_sales_at_cutoff(sales_rows, fleet, cutoff))
    net, _ = reconcile(selected, fleet)
    metadata = _analysis_metadata(master_rows)
    grouped = _analysis_groups(net)
    km_lookup = erp.build_km_lookup(odometer_history)
    return [
        _analysis_movement(key, group, fleet, metadata, km_lookup) for key, group in grouped.items()
    ]
