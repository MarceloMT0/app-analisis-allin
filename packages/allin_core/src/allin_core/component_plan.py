"""Apply Allin's plan changes to effective rows without changing imported sources."""

from collections import defaultdict
from dataclasses import dataclass

from allin_contracts.component_plan import MAX_PLAN_ITEMS

from allin_core.compatibility import normalized
from allin_core.component_management import (
    build_component_catalog,
    normalized_code,
)
from allin_core.maintenance_package import PlanSourceRow, parse_plan_mps
from allin_core.preventive_status import is_active, normalize_family


@dataclass(frozen=True, slots=True)
class ComponentPlanSetting:
    id: int
    component: str
    system: str
    family: str
    maintenance_type: str
    mode: str
    items: list[dict]


def plan_activity_key(code, activity, activity_type):
    types = {normalized(value) for value in str(activity_type or "").split("|")}
    # Plan consumers identify an inspection by its imported type token.
    if "INSPECCIÓN" in types:
        types.remove("INSPECCIÓN")
        types.add("INSPECCION")
    return (
        normalized_code(code),
        normalized(activity),
        tuple(sorted(types - {""})),
    )


def source_activity_key(row):
    return plan_activity_key(
        row.get("CODIGO_PRODUCTO"), row.get("ACTIVIDADES"), row.get("TIPOS_ACTIVIDAD")
    )


def family_plan_slots(plan_rows, codes, family):
    slots = defaultdict(list)
    for source in plan_rows:
        row = source.values
        if (
            normalized_code(row.get("CODIGO_PRODUCTO")) in codes
            and is_active(row.get("ACTIVO_PLAN"))
            and normalize_family(row.get("FAMILIA")) == family
        ):
            for mp in parse_plan_mps(row.get("MP_APLICA")):
                slots[mp].append(source)
    return slots


def available_plan_slots(plan_rows, sequence_rows, special_rows):
    families = defaultdict(set)
    for rows, active_key, mp_keys in (
        (plan_rows, "ACTIVO_PLAN", ("MP_APLICA",)),
        (sequence_rows, "ACTIVO", ("MP_ACTUAL", "MP_SIGUIENTE_BASE")),
        (special_rows, "ACTIVO", ("MP_BASE", "MP_ESPECIAL")),
    ):
        for source in rows:
            row = source.values
            family = normalize_family(row.get("FAMILIA"))
            if family and is_active(row.get(active_key)):
                for key in mp_keys:
                    families[family].update(parse_plan_mps(row.get(key)))
    return {
        family: sorted(mps - {"MP0"}, key=lambda mp: (int(mp[2:]), mp))
        for family, mps in sorted(families.items())
        if mps - {"MP0"}
    }


def manual_plan_rows(setting, codes):
    return [
        PlanSourceRow(
            # Source rows from workbooks are positive. Keep a stable identity for execution.
            -(setting.id * MAX_PLAN_ITEMS + index),
            {
                "FAMILIA": setting.family,
                "MP_APLICA": setting.maintenance_type,
                "ACTIVO_PLAN": "SI",
                "CODIGO_PRODUCTO": item["code"],
                "ACTIVIDADES": item["activity"],
                "TIPOS_ACTIVIDAD": item["activity_type"],
                "CANTIDAD": item["quantity"],
                "UNIDAD": item["unit"],
            },
        )
        for index, item in enumerate(setting.items)
        if item["code"] in codes
    ]


def _manual_plan_changes(overrides, scopes):
    codes_by_scope = defaultdict(set)
    for code, scope in scopes.items():
        codes_by_scope[scope].add(code)
    added = []
    replaced = {}
    for key, setting in overrides.items():
        if setting.mode == "manual":
            rows = manual_plan_rows(setting, codes_by_scope[key[:2]])
            added.extend(rows)
            replaced[key] = {source_activity_key(row.values) for row in rows}
    return added, replaced


def _effective_activity(source, scope, overrides, replaced):
    row = source.values
    family = normalize_family(row.get("FAMILIA"))
    mps = parse_plan_mps(row.get("MP_APLICA"))
    activity = source_activity_key(row)
    remaining = []
    for mp in mps:
        key = (*scope, family, mp)
        setting = overrides.get(key)
        if not setting or (setting.mode == "manual" and activity not in replaced[key]):
            remaining.append(mp)
    if remaining == mps:
        return source
    if remaining:
        return PlanSourceRow(source.row_number, {**row, "MP_APLICA": " | ".join(remaining)})
    return None


def apply_component_plan_settings(plan_rows, master_rows, classifications, settings):
    overrides = {
        (row.component, row.system, row.family, row.maintenance_type): row
        for row in settings
        if row.mode != "inherited"
    }
    if not overrides:
        return plan_rows

    scopes = {
        item.code: (
            normalized(item.effective_component),
            normalized(item.effective_system),
        )
        for item in build_component_catalog([], master_rows, classifications)
    }
    added, replaced = _manual_plan_changes(overrides, scopes)
    affected = {key[:2] for key in overrides}
    result = []
    for source in plan_rows:
        row = source.values
        scope = scopes.get(normalized_code(row.get("CODIGO_PRODUCTO")))
        if scope not in affected or not is_active(row.get("ACTIVO_PLAN")):
            result.append(source)
            continue
        effective = _effective_activity(source, scope, overrides, replaced)
        if effective is not None:
            result.append(effective)
    result.extend(added)
    return result
