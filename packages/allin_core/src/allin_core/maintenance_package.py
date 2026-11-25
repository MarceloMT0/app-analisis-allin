"""Next-MP plan contents, extracted from legacy build_preventive_tracking.

No ERP consumption, execution verification or grease-cycle calculations here.
"""

import math
import re
from dataclasses import dataclass
from typing import Any

from allin_core.identifiers import normalize_identifier
from allin_core.preventive_status import is_active, normalize_family

PACKAGE_RULES_VERSION = "maintenance-package-v1"


@dataclass(frozen=True, slots=True)
class PlanSourceRow:
    row_number: int
    values: dict[str, Any]


@dataclass(frozen=True, slots=True)
class PlannedItem:
    source_row: int
    master_source_rows: tuple[int, ...]
    kind: str
    code: str
    description: str
    component: str
    system: str
    activity: str
    activity_types: tuple[str, ...]
    quantity: float | None
    unit: str
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MaintenancePackage:
    rules_version: str
    family: str
    maintenance_type: str
    status: str
    message: str
    changes: tuple[PlannedItem, ...]
    tasks: tuple[PlannedItem, ...]
    pending: tuple[PlannedItem, ...]


def parse_plan_mps(value: Any) -> list[str]:
    # Preserve legacy's explicit MP list; an MP6 does not implicitly include MP1.
    values = {
        token.upper() for token in re.findall(r"MP\s*\d+", normalize_identifier(value).upper())
    }
    return sorted(
        (value.replace(" ", "") for value in values),
        key=lambda value: int(re.search(r"\d+", value).group()),
    )


def plan_quantity(row: dict[str, Any], mp: str) -> tuple[float | None, str | None]:
    raw = row.get("CANTIDAD")
    for token, quantity in re.findall(
        r"(MP\s*\d+)\s*:\s*([\d.,]+)", normalize_identifier(row.get("CANTIDAD_POR_MP")), re.I
    ):
        if token.upper().replace(" ", "") == mp:
            raw = quantity
            break
    if raw is None or raw == "":
        return None, "Cantidad no indicada en el plan."
    try:
        value = float(str(raw).replace("%", "").replace(",", ".").strip())
        if "%" in str(raw):
            value /= 100
        if not math.isfinite(value):
            raise ValueError
    except (ValueError, TypeError):
        # Unknown is not zero; display an explicit data-quality issue, never invent a quantity.
        return None, "Cantidad no valida en el plan; revisar la fuente."
    return round(value, 6), None


def _master_precedence(source):
    row = source.values
    return (
        not is_active(row.get("Activo en Ficha")),
        not bool(normalize_identifier(row.get("Componente Controlado"))),
        not bool(normalize_identifier(row.get("Sistema"))),
    )


def _master_package_evidence(rows):
    chosen = min(rows, key=_master_precedence)
    components = {
        component.upper()
        for source in rows
        if (component := normalize_identifier(source.values.get("Componente Controlado")))
    }
    return chosen.values, len(components) > 1, tuple(source.row_number for source in rows)


def _package_master_index(master_rows):
    candidates: dict[str, list[PlanSourceRow]] = {}
    for source in master_rows:
        code = normalize_identifier(source.values.get("Codigo Producto")).upper()
        if code:
            candidates.setdefault(code, []).append(source)
    return {code: _master_package_evidence(rows) for code, rows in candidates.items()}


def _plan_item_template(source, masters):
    row = source.values
    code = normalize_identifier(row.get("CODIGO_PRODUCTO")).upper()
    activity_types = tuple(
        dict.fromkeys(
            part.strip()
            for part in normalize_identifier(row.get("TIPOS_ACTIVIDAD")).upper().split("|")
            if part.strip()
        )
    )
    item_kind = _activity_kind(activity_types, code)
    master, ambiguous, master_rows_used = masters.get(code, ({}, False, ()))
    return (
        {
            "source_row": source.row_number,
            "master_source_rows": master_rows_used,
            "kind": item_kind,
            "code": code,
            "description": normalize_identifier(row.get("DESCRIPCION_ERP"))
            or normalize_identifier(master.get("Descripcion ERP")),
            "component": ""
            if ambiguous
            else normalize_identifier(master.get("Componente Controlado")),
            "system": normalize_identifier(master.get("Sistema")),
            "activity": normalize_identifier(row.get("ACTIVIDADES")),
            "activity_types": activity_types,
            "unit": normalize_identifier(row.get("UNIDAD")),
        },
        bool(master),
        ambiguous,
    )


def _activity_kind(activity_types, code):
    if "CAMBIO" not in activity_types:
        return "task"
    return "pending" if not code or "COTIZAR" in code else "change"


def _planned_item_warnings(template, classified, ambiguous, quantity_warning):
    kind, activity_types = template["kind"], template["activity_types"]
    warnings = []
    if kind == "pending":
        warnings.append("Codigo de repuesto pendiente en el plan.")
    if ambiguous:
        warnings.append("Clasificacion ambigua en el maestro; se conserva el codigo del plan.")
    if kind != "task" and quantity_warning:
        warnings.append(quantity_warning)
    if kind == "change" and not classified:
        warnings.append("Codigo sin clasificacion en el maestro; se mantiene en el plan.")
    if not activity_types or activity_types == ("SIN TIPO",):
        warnings.append("Tipo de actividad pendiente de definir en el plan.")
    return tuple(warnings)


def build_package_catalog(
    plan_rows: list[PlanSourceRow], master_rows: list[PlanSourceRow]
) -> dict[tuple[str, str], tuple[PlannedItem, ...]]:
    masters = _package_master_index(master_rows)
    catalog: dict[tuple[str, str], list[PlannedItem]] = {}
    for source in plan_rows:
        row = source.values
        if not is_active(row.get("ACTIVO_PLAN")):
            continue
        family = normalize_family(row.get("FAMILIA"))
        if not family:
            continue
        template, classified, ambiguous = _plan_item_template(source, masters)
        for mp in parse_plan_mps(row.get("MP_APLICA")):
            quantity, quantity_warning = plan_quantity(row, mp)
            warnings = _planned_item_warnings(template, classified, ambiguous, quantity_warning)
            catalog.setdefault((family, mp), []).append(
                PlannedItem(**template, quantity=quantity, warnings=warnings)
            )
    return {key: tuple(items) for key, items in catalog.items()}


def available_maintenance_types(
    family: str, catalog: dict[tuple[str, str], tuple[PlannedItem, ...]]
) -> list[str]:
    family_key = normalize_family(family)
    values = {mp for (candidate_family, mp) in catalog if candidate_family == family_key}
    return sorted(values, key=lambda value: int(re.search(r"\d+", value).group()))


def _package_status(mp, has_family_plan, items, pending):
    if not re.fullmatch(r"MP\d+", mp):
        return (
            "no_next_mp",
            "No hay un proximo MP calculado. Revisa el ultimo MP y el plan de la familia.",
        )
    if not items and not has_family_plan:
        return (
            "no_family_plan",
            "La familia no tiene un plan MP activo. No se asume el plan de otra familia.",
        )
    if not items:
        return "no_package", "Este MP no tiene trabajos ni repuestos activos definidos en el plan."
    status = "review" if pending or any(item.warnings for item in items) else "ready"
    return (
        status,
        "Contenido del plan para preparar el proximo MP; no confirma trabajos ejecutados.",
    )


def next_maintenance_package(
    family: str,
    maintenance_type: str,
    has_family_plan: bool,
    catalog: dict[tuple[str, str], tuple[PlannedItem, ...]],
) -> MaintenancePackage:
    mp = normalize_identifier(maintenance_type).upper().replace(" ", "")
    items = catalog.get((normalize_family(family), mp), ())
    changes = tuple(item for item in items if item.kind == "change")
    tasks = tuple(item for item in items if item.kind == "task")
    pending = tuple(item for item in items if item.kind == "pending")
    status, message = _package_status(mp, has_family_plan, items, pending)
    return MaintenancePackage(
        PACKAGE_RULES_VERSION, family, maintenance_type, status, message, changes, tasks, pending
    )
