"""Read model for the vehicle sheet, built from shared component evidence.

The first web cut intentionally uses the same conservative ERP/app evidence and
family-plan frequencies as ``component-progress-v2``. Historical-life fallback,
overhaul and physical verification remain outside this contract until parity is
extracted explicitly from the legacy Ficha profile.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from itertools import chain
from typing import Any

from allin_core import erp_events as erp
from allin_core.component_progress import ComponentContext, item_progress
from allin_core.component_tracking import component_scope, tracked_scopes
from allin_core.identifiers import normalize_identifier
from allin_core.maintenance_package import PlannedItem, PlanSourceRow
from allin_core.preventive_status import STATUS_OPERATIVE, is_active, normalize_family

VEHICLE_SHEET_VERSION = "vehicle-sheet-v5-explicit-tracking"
DEFAULT_UPCOMING_THRESHOLD = 0.10
STATE_PRIORITY = {
    "Vencido": 0,
    "Proximo": 1,
    "Revisar": 2,
    "Sin registro": 3,
    "Sin referencia": 4,
    "Vigente": 5,
    "Inoperativo": 6,
}


def component_upcoming_threshold(parameter_rows: list[dict[str, Any]]) -> float:
    values = {
        normalize_identifier(row.get("Parametro")).upper(): row.get("Valor")
        for row in parameter_rows
    }
    threshold = erp.num(values.get("UMBRAL_PROXIMO_PCT"), DEFAULT_UPCOMING_THRESHOLD)
    return threshold if 0 < threshold < 1 else DEFAULT_UPCOMING_THRESHOLD


def _activity_types(row: dict[str, Any]) -> set[str]:
    return {
        token.strip()
        for token in erp.upper_key(row.get("TIPOS_ACTIVIDAD")).split("|")
        if token.strip()
    }


def _component_definitions(
    master_rows: list[PlanSourceRow],
    tracking_overrides: dict[tuple[str, str], bool] | None = None,
) -> tuple[dict[tuple[str, str], dict[str, Any]], dict[str, set[tuple[str, str]]]]:
    definitions: dict[tuple[str, str], dict[str, Any]] = {}
    by_code: dict[str, set[tuple[str, str]]] = defaultdict(set)
    followed = tracked_scopes((source.values for source in master_rows), tracking_overrides)
    for source in master_rows:
        row = source.values
        if component_scope(row) not in followed:
            continue
        component = normalize_identifier(row.get("Componente Controlado"))
        system = normalize_identifier(row.get("Sistema"))
        code = erp.upper_key(row.get("Codigo Producto"))
        if not component:
            continue
        key = (component.upper(), system.upper())
        definition = definitions.setdefault(
            key,
            {
                "component": component,
                "system": system,
                "codes": set(),
                "master_source_rows": set(),
            },
        )
        if code:
            definition["codes"].add(code)
            by_code[code].add(key)
        definition["master_source_rows"].add(source.row_number)
    return definitions, by_code


def _planned_component_rows(plan_rows, family_key, by_code):
    plan_codes = defaultdict(set)
    plan_source_rows = defaultdict(set)
    for source in plan_rows:
        row = source.values
        if (
            not is_active(row.get("ACTIVO_PLAN"))
            or normalize_family(row.get("FAMILIA")) != family_key
            or "CAMBIO" not in _activity_types(row)
        ):
            continue
        code = erp.upper_key(row.get("CODIGO_PRODUCTO"))
        for key in by_code.get(code, ()):
            plan_codes[key].add(code)
            plan_source_rows[key].add(source.row_number)
    return plan_codes, plan_source_rows


def _observed_component_keys(padron, context):
    observed = {
        (component, system)
        for candidate, component, system in chain(context.latest, context.recorded_component)
        if candidate == padron
    }
    cutoff = context.cutoff.isoformat()
    observed.update(
        (row["component"], row["system"])
        for row in context.interventions
        if row["padron"] == padron and row["performed_on"] <= cutoff
    )
    return observed


def _independent_codes_for_family(policy, family_key):
    return {
        item.code.upper()
        for item in policy.code_families
        if any(normalize_family(value) == family_key for value in item.families)
    }


def _independent_component_keys(definitions, policies, family_key):
    selected = set()
    for policy in policies:
        component = policy.component.upper()
        keys = [key for key in definitions if key[0] == component]
        if policy.restrict_codes_by_family:
            valid_codes = _independent_codes_for_family(policy, family_key)
            keys = [key for key in keys if definitions[key]["codes"] & valid_codes]
        selected.update(keys)
    return selected


def _selected_components(
    padron: str,
    family: str,
    plan_rows: list[PlanSourceRow],
    definitions: dict[tuple[str, str], dict[str, Any]],
    by_code: dict[str, set[tuple[str, str]]],
    context: ComponentContext,
) -> tuple[set[tuple[str, str]], dict[tuple[str, str], set[str]], dict[tuple[str, str], set[int]]]:
    family_key = normalize_family(family)
    plan_codes, plan_source_rows = _planned_component_rows(plan_rows, family_key, by_code)
    selected = set(plan_codes)
    selected.update(key for key in _observed_component_keys(padron, context) if key in definitions)
    selected.update(
        _independent_component_keys(definitions, context.independent_policies.values(), family_key)
    )
    return selected, plan_codes, plan_source_rows


def _observed_component_code(padron, key, context):
    recorded = context.recorded_component.get((padron, *key))
    if recorded and recorded.code:
        return recorded.code.upper()
    event = context.latest.get((padron, *key))
    if event:
        return next((code for code in str(event[3]).split(" | ") if code), None)
    return None


def _representative_code(
    padron: str,
    key: tuple[str, str],
    definition: dict[str, Any],
    plan_codes: set[str],
    context: ComponentContext,
    family: str,
) -> str:
    observed = _observed_component_code(padron, key, context)
    if observed:
        return observed
    if plan_codes:
        return min(plan_codes)
    candidates = set(definition["codes"])
    policy = context.independent_policies.get(key[0])
    if policy and policy.restrict_codes_by_family:
        candidates &= _independent_codes_for_family(policy, normalize_family(family))
    return min(candidates, default="")


def _state_for_progress(
    progress: dict[str, Any],
    operational_status: str,
    upcoming_threshold: float,
) -> str:
    if normalize_identifier(operational_status).upper() != STATUS_OPERATIVE:
        return "Inoperativo"
    if progress["evidence"] is None:
        return "Sin registro"
    if progress["reason"]:
        if progress["frequency_km"] is None and "frecuencia" in progress["reason"].lower():
            return "Sin referencia"
        return "Revisar"
    percent = progress["percent"]
    if percent is None:
        return "Revisar"
    if percent >= 100:
        return "Vencido"
    if percent >= (1 - upcoming_threshold) * 100:
        return "Proximo"
    return "Vigente"


def _sheet_items(items):
    ordered = sorted(
        items,
        key=lambda item: (
            STATE_PRIORITY.get(item["state"], 99),
            item["progress"]["remaining_km"]
            if item["progress"]["remaining_km"] is not None
            else float("inf"),
            item["system"].upper(),
            item["component"].upper(),
        ),
    )
    return {
        "state_counts": dict(sorted(Counter(item["state"] for item in ordered).items())),
        "components": ordered,
    }


def update_vehicle_sheet_tracking(sheet, hidden, added):
    return {
        **sheet,
        **_sheet_items(
            [
                item
                for item in sheet["components"]
                if component_scope(
                    {"Componente Controlado": item["component"], "Sistema": item["system"]}
                )
                not in hidden
            ]
            + added
        ),
    }


def build_vehicle_component_sheet(
    *,
    padron: str,
    family: str,
    operational_status: str,
    plan_rows: list[PlanSourceRow],
    master_rows: list[PlanSourceRow],
    context: ComponentContext,
    upcoming_threshold: float = DEFAULT_UPCOMING_THRESHOLD,
    tracking_overrides: dict[tuple[str, str], bool] | None = None,
) -> dict[str, Any]:
    """Publish relevant planned/observed components for one vehicle.

    Components unrelated to both the vehicle's family plan and its recorded
    movements are omitted; this avoids presenting hundreds of global catalog
    entries as if they belonged to the selected vehicle.
    """

    definitions, by_code = _component_definitions(master_rows, tracking_overrides)
    selected, plan_codes, plan_source_rows = _selected_components(
        padron, family, plan_rows, definitions, by_code, context
    )
    items: list[dict[str, Any]] = []
    for key in selected:
        definition = definitions[key]
        code = _representative_code(padron, key, definition, plan_codes[key], context, family)
        planned = PlannedItem(
            source_row=min(plan_source_rows[key], default=0),
            master_source_rows=tuple(sorted(definition["master_source_rows"])),
            kind="change",
            code=code,
            description=definition["component"],
            component=definition["component"],
            system=definition["system"],
            activity="",
            activity_types=("CAMBIO",),
            quantity=None,
            unit="",
            warnings=(),
        )
        calculated = item_progress(
            planned,
            family,
            padron,
            context,
            allow_independent=not bool(plan_codes[key]),
        )
        progress = calculated["progress"]
        state = _state_for_progress(progress, operational_status, upcoming_threshold)
        evidence_codes = progress["evidence"]["codes"] if progress["evidence"] else []
        items.append(
            {
                "component": definition["component"],
                "system": definition["system"],
                "state": state,
                "planned": bool(plan_codes[key]),
                "catalog_codes": sorted(definition["codes"]),
                "plan_codes": sorted(plan_codes[key]),
                "last_codes": evidence_codes,
                "progress": progress,
            }
        )
    readings = [row for row in context.km.get(padron, []) if row[0] <= context.cutoff]
    return {
        "rules_version": VEHICLE_SHEET_VERSION,
        "cutoff_date": context.cutoff.isoformat(),
        "current_odometer_km": round(readings[-1][2], 3) if readings else None,
        "last_reading_date": readings[-1][0].isoformat() if readings else None,
        "upcoming_threshold": upcoming_threshold,
        **_sheet_items(items),
    }
