"""Normalized, traceable movements used by the Analysis module."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

from allin_core import erp_events as erp
from allin_core.maintenance_package import PlanSourceRow

ANALYSIS_RULES_VERSION = "analysis-general-v2"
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


def _optional_number(value: Any) -> float | None:
    if value in (None, ""):
        return None
    number = erp.num(value)
    return number if math.isfinite(number) else None


def build_analysis_movements(
    plan_rows: Iterable[PlanSourceRow],
    master_rows: Iterable[PlanSourceRow],
    sales_rows: Iterable[PlanSourceRow],
    fleet: dict[str, list[Any]],
    odometer_history: dict[str, list[tuple[date, float, float]]],
    cutoff: date,
) -> list[AnalysisMovement]:
    """Build classified net ERP movements at a fixed source cutoff.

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

    net_movements, cancellations = erp.salidas_netas_por_anulacion(selected, fleet)
    units_by_event: dict[tuple[date, str, str, str, str], set[str]] = {}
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
        units_by_event.setdefault(event_key, set()).add(
            erp.upper_key(row.get("Unidad Medida") or row.get("Unidad"))
        )
    fact_rows = erp.build_salidas_eventos(
        {
            "PlanComponentes": [source.values for source in plan_rows],
            "Maestro": [source.values for source in master_rows],
        },
        fleet,
        odometer_history,
        net_movements,
        cancellations,
    )[4]

    result: list[AnalysisMovement] = []
    for row in fact_rows:
        movement_date = erp.as_date(row[0])
        if movement_date is None:
            continue
        event_key = (
            movement_date,
            erp.key(row[2]),
            erp.key(row[3]),
            erp.upper_key(row[5]),
            erp.key(row[6]),
        )
        units = units_by_event.get(event_key, set())
        unit = next(iter(units)) if len(units) == 1 else ""
        result.append(
            AnalysisMovement(
                movement_date=movement_date,
                movement_month=erp.key(row[1]),
                work_order=erp.key(row[2]),
                padron=erp.key(row[3]),
                family=erp.key(row[4]),
                code=erp.upper_key(row[5]),
                description=erp.key(row[6]),
                quantity=erp.num(row[7]),
                unit=unit,
                condition=erp.historical_condition_from_code(row[5]),
                movement_count=int(erp.num(row[8])),
                component=erp.key(row[9]),
                system=erp.key(row[10]),
                frequency_km=_optional_number(row[11]),
                reference_price=_optional_number(row[12]),
                currency=erp.key(row[13]),
                estimated_cost=_optional_number(row[14]),
                odometer_km=_optional_number(row[15]),
            )
        )
    return result
