"""Effective component catalog and user-approved corrections.

Imported rows remain immutable.  These functions build an in-memory effective
view for calculations and for the component review screen.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from math import isclose, isfinite
from typing import Any

from allin_core.identifiers import (
    normalize_identifier,
    normalize_maintenance_type,
    parse_excel_date,
)
from allin_core.maintenance_package import PlanSourceRow, parse_plan_mps, plan_quantity
from allin_core.preventive_status import (
    PlanSequenceOverride,
    build_preventive_plan,
    is_active,
    maintenance_order,
    normalize_family,
)


class ComponentOverrideConflict(ValueError):
    """Raised when two active corrections assign incompatible meanings."""


@dataclass(frozen=True, slots=True)
class ComponentClassificationOverride:
    code: str
    component: str
    system: str
    equivalent_codes: tuple[str, ...] = ()
    version: int | None = None


@dataclass(frozen=True, slots=True)
class ComponentFrequencyOverride:
    component: str
    family: str
    frequency_km: float
    version: int | None = None


def _plan_frequency_observations(plan_rows, components_by_code):
    observed = defaultdict(set)
    for source in plan_rows:
        row = source.values
        if not is_active(row.get("ACTIVO_PLAN")) or "CAMBIO" not in _activity_types(
            row.get("TIPOS_ACTIVIDAD")
        ):
            continue
        family = normalize_family(row.get("FAMILIA"))
        code = normalized_code(row.get("CODIGO_PRODUCTO"))
        components = components_by_code.get(code, ())
        if family and len(components) == 1:
            component = next(iter(components))
            observed[(family, component)].add(_number(row.get("FRECUENCIA_KM")))
    return observed


def infer_plan_component_frequencies(
    plan_rows: list[PlanSourceRow],
    master_rows: list[PlanSourceRow],
    classifications: Iterable[ComponentClassificationOverride] = (),
) -> tuple[ComponentFrequencyOverride, ...]:
    """Seed only uniform positive frequencies from every active change row."""
    effective_plan, effective_master = apply_component_overrides(
        plan_rows, master_rows, classifications
    )
    observed = _plan_frequency_observations(
        effective_plan, _active_components_by_code(effective_master)
    )
    return tuple(
        ComponentFrequencyOverride(component, family, next(iter(values)))
        for (family, component), values in sorted(observed.items())
        if len(values) == 1 and None not in values
    )


@dataclass(frozen=True, slots=True)
class IndependentFrequencyRule:
    """Optional frequency exception for an independently controlled component."""

    frequency_km: float
    code: str = ""
    family: str = ""


@dataclass(frozen=True, slots=True)
class ComponentCodeFamilies:
    """Families where one component code is accepted when compatibility is restricted."""

    code: str
    families: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class IndependentComponentPolicy:
    """Kilometre control for a component that does not belong to an active plan."""

    component: str
    default_frequency_km: float
    vary_by_code: bool = False
    vary_by_family: bool = False
    restrict_codes_by_family: bool = False
    frequency_rules: tuple[IndependentFrequencyRule, ...] = ()
    code_families: tuple[ComponentCodeFamilies, ...] = ()
    version: int | None = None


def _independent_master_values(frequencies_by_code):
    raw_by_code = defaultdict(list)
    for raw_code, values in frequencies_by_code.items():
        code = normalized_code(raw_code)
        if code:
            raw_by_code[code].extend(values)
    return raw_by_code


def _common_master_frequency(raw_values):
    values = set()
    for value in raw_values:
        if value is None or not _valid_override_frequency(value):
            return None
        values.add(round(float(value), 6))
    return next(iter(values)) if len(values) == 1 else None


def _resolved_master_frequencies(codes, frequencies_by_code):
    raw = _independent_master_values(frequencies_by_code)
    resolved = {}
    for code in codes:
        frequency = _common_master_frequency(raw.get(code, ()))
        if frequency is None:
            return {}
        resolved[code] = frequency
    return resolved


def infer_independent_policy_from_master(
    component: str,
    codes: Iterable[str],
    frequencies_by_code: Mapping[str, Iterable[float | None]],
) -> IndependentComponentPolicy | None:
    """Choose the most common unambiguous frequency, preferring the shortest on ties."""
    component = normalized_component(component)
    codes = sorted(set(filter(None, map(normalized_code, codes))))
    if not component or not codes:
        return None
    resolved = _resolved_master_frequencies(codes, frequencies_by_code)
    if not resolved:
        return None
    counts = Counter(resolved.values())
    max_occurrences = max(counts.values())
    default = min(value for value, count in counts.items() if count == max_occurrences)
    rules = tuple(
        IndependentFrequencyRule(code=code, frequency_km=frequency)
        for code, frequency in sorted(resolved.items())
        if frequency != default
    )
    return IndependentComponentPolicy(
        component=component,
        default_frequency_km=default,
        vary_by_code=len(counts) > 1,
        frequency_rules=rules,
    )


def _require_independent_dimensions(policy, code, family):
    if not policy.vary_by_code and code:
        raise ComponentOverrideConflict(
            "Activa la variación por código antes de agregar esa frecuencia."
        )
    if not policy.vary_by_family and family:
        raise ComponentOverrideConflict(
            "Activa la variación por familia antes de agregar esa frecuencia."
        )
    if policy.vary_by_code and not code:
        raise ComponentOverrideConflict("La excepción necesita un código.")
    if policy.vary_by_family and not family:
        raise ComponentOverrideConflict("La excepción necesita una familia.")


def _normalize_independent_rule(raw, policy, allowed_codes, allowed_families):
    code = normalized_code(raw.code)
    family = normalize_family(raw.family)
    _require_independent_dimensions(policy, code, family)
    if code and code not in allowed_codes:
        raise ComponentOverrideConflict(f"El código {code} no pertenece al componente.")
    if family and family not in allowed_families:
        raise ComponentOverrideConflict(f"La familia {family} no pertenece a la flota.")
    if not _valid_override_frequency(raw.frequency_km):
        raise ComponentOverrideConflict("Toda excepción debe ser mayor que cero.")
    return IndependentFrequencyRule(code=code, family=family, frequency_km=float(raw.frequency_km))


def _independent_frequency_rules(policy, allowed_codes, allowed_families):
    rules = {}
    for raw in policy.frequency_rules:
        rule = _normalize_independent_rule(raw, policy, allowed_codes, allowed_families)
        target = rule.code, rule.family
        if target in rules:
            raise ComponentOverrideConflict("Cada excepción de frecuencia debe ser única.")
        rules[target] = rule
    return rules


def _independent_code_families(policy, allowed_codes, allowed_families):
    compatibility = {}
    for raw in policy.code_families:
        code = normalized_code(raw.code)
        families = set(filter(None, map(normalize_family, raw.families)))
        if code not in allowed_codes:
            raise ComponentOverrideConflict(f"El código {code} no pertenece al componente.")
        if code in compatibility:
            raise ComponentOverrideConflict("Cada código debe tener una sola lista de familias.")
        if families - allowed_families:
            raise ComponentOverrideConflict("La compatibilidad contiene una familia desconocida.")
        if policy.restrict_codes_by_family and not families:
            raise ComponentOverrideConflict(
                f"Selecciona al menos una familia válida para el código {code}."
            )
        compatibility[code] = ComponentCodeFamilies(code=code, families=tuple(sorted(families)))
    return compatibility


def _validate_independent_compatibility(policy, allowed_codes, rules, compatibility):
    if not policy.restrict_codes_by_family:
        if compatibility:
            raise ComponentOverrideConflict(
                "Activa la restricción por familia antes de definir compatibilidades."
            )
        return
    if compatibility.keys() != allowed_codes:
        raise ComponentOverrideConflict(
            "Define las familias válidas para todos los códigos del componente."
        )
    if policy.vary_by_code and policy.vary_by_family:
        for rule in rules.values():
            if rule.family not in compatibility[rule.code].families:
                raise ComponentOverrideConflict(
                    f"El código {rule.code} no es válido para la familia {rule.family}."
                )


def normalize_independent_component_policy(
    policy: IndependentComponentPolicy,
    *,
    codes: Iterable[str],
    families: Iterable[str],
) -> IndependentComponentPolicy:
    """Validate dimensions, frequency and applicability for independent control."""
    component = normalized_component(policy.component)
    allowed_codes = set(filter(None, map(normalized_code, codes)))
    allowed_families = set(filter(None, map(normalize_family, families)))
    if not component:
        raise ComponentOverrideConflict("El control independiente necesita un componente.")
    if not _valid_override_frequency(policy.default_frequency_km):
        raise ComponentOverrideConflict("La frecuencia base debe ser mayor que cero.")
    rules = _independent_frequency_rules(policy, allowed_codes, allowed_families)
    compatibility = _independent_code_families(policy, allowed_codes, allowed_families)
    _validate_independent_compatibility(policy, allowed_codes, rules, compatibility)
    return IndependentComponentPolicy(
        component=component,
        default_frequency_km=float(policy.default_frequency_km),
        vary_by_code=policy.vary_by_code,
        vary_by_family=policy.vary_by_family,
        restrict_codes_by_family=policy.restrict_codes_by_family,
        frequency_rules=tuple(rules[key] for key in sorted(rules)),
        code_families=tuple(compatibility[code] for code in sorted(compatibility)),
        version=policy.version,
    )


def resolve_independent_component_frequency(
    policy: IndependentComponentPolicy,
    *,
    code: str,
    family: str,
) -> tuple[float | None, str]:
    """Resolve one independent frequency or explain why the code is not applicable."""

    code_key = normalized_code(code)
    family_key = normalize_family(family)
    if policy.restrict_codes_by_family:
        allowed = {
            normalized_code(item.code): {normalize_family(value) for value in item.families}
            for item in policy.code_families
        }.get(code_key, set())
        if family_key not in allowed:
            return None, "Código no válido para la familia del vehículo."
    rule_key = (
        code_key if policy.vary_by_code else "",
        family_key if policy.vary_by_family else "",
    )
    rules = {
        (normalized_code(item.code), normalize_family(item.family)): item.frequency_km
        for item in policy.frequency_rules
    }
    return rules.get(rule_key, policy.default_frequency_km), "Control independiente"


@dataclass(frozen=True, slots=True)
class ComponentPlanUsage:
    source_row: int
    family: str
    activity: str
    activity_types: tuple[str, ...]
    maintenance_types: tuple[str, ...]
    frequency_km: float | None
    description: str = ""
    quantity_by_mp: tuple[tuple[str, float | None], ...] = ()
    unit: str = ""


@dataclass(frozen=True, slots=True)
class ErpDescriptionEvidence:
    description: str
    movement_count: int
    last_movement_date: date | None


@dataclass(frozen=True, slots=True)
class ComponentCatalogObservation:
    kind: str
    message: str
    family: str = ""
    activity: str = ""
    source_row: int | None = None
    padrons: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ComponentCatalogItem:
    code: str
    erp_name: str
    imported_component: str
    imported_system: str
    effective_component: str
    effective_system: str
    equivalent_codes: tuple[str, ...]
    families: tuple[str, ...]
    activities: tuple[str, ...]
    plan_usages: tuple[ComponentPlanUsage, ...]
    frequency_km: float | None
    status: str
    issues: tuple[str, ...]
    classification_version: int | None
    is_active: bool = True
    activity_version: int | None = None
    observations: tuple[ComponentCatalogObservation, ...] = ()


def apply_code_activity(items, states: Mapping[str, tuple[bool, int]]):
    """Availability belongs to the exact ERP code, independent of classification groups."""
    return [
        replace(item, is_active=states[item.code][0], activity_version=states[item.code][1])
        if item.code in states
        else item
        for item in items
    ]


@dataclass(frozen=True, slots=True)
class ControlledComponentGroup:
    component: str
    system: str
    systems: tuple[str, ...]
    codes: tuple[str, ...]
    families: tuple[str, ...]
    issues: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FamilyPlanComponentActivity:
    """One effective component activity in a vehicle-family plan."""

    family: str
    activity: str
    component: str
    system: str
    activity_role: str
    activity_types: tuple[str, ...]
    maintenance_types: tuple[str, ...]
    codes: tuple[str, ...]
    frequency_km: float | None
    frequency_role: str
    conflicting: bool
    source_rows: tuple[int, ...]
    parts: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True, slots=True)
class FamilyPlanSequenceStep:
    """One ordered transition in the ordinary preventive cycle."""

    current_maintenance: str
    next_maintenance: str
    interval_km: float
    imported_interval_km: float
    override_version: int | None = None


@dataclass(frozen=True, slots=True)
class FamilyPlanSpecialMaintenance:
    """A higher-level MP that replaces a base MP at a kilometre milestone."""

    base_maintenance: str
    special_maintenance: str
    milestone_km: float
    repetition_km: float
    tolerance_km: float


@dataclass(frozen=True, slots=True)
class FamilyPlanStructure:
    """Readable structure of a family plan without vehicle-specific calculation."""

    family: str
    sequence_steps: tuple[FamilyPlanSequenceStep, ...]
    special_maintenances: tuple[FamilyPlanSpecialMaintenance, ...]


def normalized_code(value: Any) -> str:
    return normalize_identifier(value).upper()


def normalized_component(value: Any) -> str:
    return normalize_identifier(value).upper()


def classified_component(value: Any) -> str:
    """A placeholder is evidence of missing classification, never a component."""
    component = normalized_component(value)
    return "" if " ".join(component.split()) == "PENDIENTE DE CLASIFICAR" else component


def summarize_erp_descriptions(
    rows: Iterable[PlanSourceRow], code: Any
) -> tuple[ErpDescriptionEvidence, ...]:
    """Summarize descriptions observed in immutable ERP movement rows.

    Descriptions are evidence for a human classification. They do not change a
    component, system or equivalence rule by themselves.
    """

    target = normalized_code(code)
    grouped: dict[str, dict[str, Any]] = {}
    for source in rows:
        row = source.values
        if normalized_code(row.get("Codigo Producto")) != target:
            continue
        description = " ".join(normalize_identifier(row.get("Descripcion")).split())
        if not description:
            continue
        key = description.upper()
        current = grouped.setdefault(
            key,
            {"description": description, "movement_count": 0, "last_movement_date": None},
        )
        current["movement_count"] += 1
        movement_date = parse_excel_date(row.get("Fecha Movimiento"))
        if movement_date is not None and (
            current["last_movement_date"] is None or movement_date > current["last_movement_date"]
        ):
            current["last_movement_date"] = movement_date

    return tuple(
        ErpDescriptionEvidence(**values)
        for values in sorted(
            grouped.values(),
            key=lambda value: (
                -value["movement_count"],
                -(
                    value["last_movement_date"].toordinal()
                    if value["last_movement_date"] is not None
                    else 0
                ),
                value["description"].upper(),
            ),
        )
    )


def _number(value: Any) -> float | None:
    if value in {None, ""}:
        return None
    try:
        number = float(str(value).replace("%", "").replace(",", ".").strip())
    except (TypeError, ValueError):
        return None
    return number if _valid_override_frequency(number) else None


def _normalized_classification(override):
    code = normalized_code(override.code)
    component = normalized_component(override.component)
    system = normalized_component(override.system)
    if not code or (system and not component):
        raise ComponentOverrideConflict(
            "La corrección necesita un componente cuando hay sistema, o ambos vacíos "
            "para dejar el código sin clasificar."
        )
    equivalent = set(filter(None, map(normalized_code, override.equivalent_codes))) - {code}
    return replace(
        override,
        code=code,
        component=component,
        system=system,
        equivalent_codes=tuple(sorted(equivalent)),
    )


def _classification_targets(
    overrides: Iterable[ComponentClassificationOverride],
) -> dict[str, ComponentClassificationOverride]:
    targets = {}
    for raw in overrides:
        rule = _normalized_classification(raw)
        for code in (rule.code, *rule.equivalent_codes):
            previous = targets.get(code)
            if previous and (previous.component, previous.system) != (rule.component, rule.system):
                raise ComponentOverrideConflict(
                    f"El código {code} pertenece a dos correcciones incompatibles."
                )
            targets[code] = rule
    return targets


def build_controlled_component_groups(
    items: Iterable[ComponentCatalogItem],
) -> list[ControlledComponentGroup]:
    """Group the effective code catalog by controlled component."""

    grouped: dict[str, list[ComponentCatalogItem]] = defaultdict(list)
    for item in items:
        component = classified_component(item.effective_component)
        if component:
            grouped[component].append(item)

    result = []
    for component, component_items in grouped.items():
        systems = tuple(
            sorted(
                {
                    normalized_component(item.effective_system)
                    for item in component_items
                    if normalized_component(item.effective_system)
                }
            )
        )
        issues = []
        if len(systems) > 1:
            issues.append("El componente está asociado a más de un sistema.")
        result.append(
            ControlledComponentGroup(
                component=component,
                system=systems[0] if len(systems) == 1 else "",
                systems=systems,
                codes=tuple(sorted({item.code for item in component_items})),
                families=tuple(
                    sorted({family for item in component_items for family in item.families})
                ),
                issues=tuple(issues),
            )
        )
    return sorted(result, key=lambda item: item.component)


def _observe(observations, kind, message, *, family="", activity="", source_row=None):
    observations.append(ComponentCatalogObservation(kind, message, family, activity, source_row))


def has_catalog_observations(item: ComponentCatalogItem) -> bool:
    return bool(classified_component(item.effective_component) and item.issues)


def resolve_classification_system(
    component: str, system: str, items: Iterable[ComponentCatalogItem]
) -> str:
    """Resolve a missing system from explicit catalog associations, never from text."""
    component = normalized_component(component)
    system = normalized_component(system)
    if not component:
        raise ComponentOverrideConflict("Selecciona un componente controlado.")
    if system:
        return system
    group = next(
        (
            group
            for group in build_controlled_component_groups(items)
            if group.component == component
        ),
        None,
    )
    systems = group.systems if group else ()
    if len(systems) > 1:
        raise ComponentOverrideConflict(
            "El componente tiene varios sistemas. Selecciona uno antes de guardar."
        )
    return systems[0] if systems else ""


def _family_component_codes(items):
    by_component = defaultdict(set)
    for item in items:
        component = normalized_component(item.effective_component)
        if component:
            by_component[component].add(item.code)
            by_component[component].update(item.equivalent_codes)
    return by_component


def _activity_role(types):
    if "CAMBIO" in types:
        return "change"
    return "review" if "INSPECCION" in types else "other"


def _family_activity_group():
    return {
        "activity_types": set(),
        "maintenance_types": set(),
        "codes": set(),
        "frequencies": set(),
        "source_rows": set(),
        "parts": [],
    }


def _record_activity(group, item, usage, component, associated):
    group["activity_types"].update(usage.activity_types)
    group["maintenance_types"].update(usage.maintenance_types)
    group["codes"].add(item.code)
    group["source_rows"].add(usage.source_row)
    group["parts"].append(
        {
            "code": item.code,
            "associated_codes": associated,
            "description": usage.description,
            "component": component,
            "quantity_by_mp": dict(usage.quantity_by_mp),
            "unit": usage.unit,
            "source_row": usage.source_row,
        }
    )
    if usage.frequency_km is not None:
        group["frequencies"].add(usage.frequency_km)


def _family_activity_groups(items):
    catalog_items = list(items)
    codes = _family_component_codes(catalog_items)
    grouped = defaultdict(_family_activity_group)
    for item in catalog_items:
        component = normalized_component(item.effective_component)
        system = normalized_component(item.effective_system)
        if not component:
            continue
        associated = None
        for usage in item.plan_usages:
            family = normalize_family(usage.family)
            activity = normalize_identifier(usage.activity)
            if not family or not activity:
                continue
            if associated is None:
                associated = tuple(sorted(codes[component] - {item.code}))
            key = family, activity, component, system, _activity_role(usage.activity_types)
            _record_activity(grouped[key], item, usage, component, associated)
    return grouped


def _frequency_role(frequency, intervals):
    if frequency is None or not intervals:
        return "unresolved"
    if any(isclose(frequency, value, rel_tol=0, abs_tol=0.01) for value in intervals):
        return "sequence_interval"
    return "component_interval"


def _family_plan_activity(key, group, intervals):
    family, activity, component, system, role = key
    frequencies = group["frequencies"]
    frequency = next(iter(frequencies)) if len(frequencies) == 1 else None
    return FamilyPlanComponentActivity(
        family=family,
        activity=activity,
        component=component,
        system=system,
        activity_role=role,
        activity_types=tuple(sorted(group["activity_types"])),
        maintenance_types=tuple(
            sorted(group["maintenance_types"], key=lambda value: int(value.removeprefix("MP")))
        ),
        codes=tuple(sorted(group["codes"])),
        frequency_km=frequency,
        frequency_role=_frequency_role(frequency, intervals.get(family, ())),
        conflicting=len(frequencies) > 1,
        source_rows=tuple(sorted(group["source_rows"])),
        parts=tuple(sorted(group["parts"], key=lambda part: (part["code"], part["source_row"]))),
    )


def build_family_plan_component_activities(
    items: Iterable[ComponentCatalogItem],
    sequence_intervals_by_family: dict[str, tuple[float, ...]] | None = None,
) -> list[FamilyPlanComponentActivity]:
    """Group changes, reviews and other work by family, exact activity and scope."""
    grouped = _family_activity_groups(items)
    intervals = {
        normalize_family(family): tuple(float(value) for value in values if value > 0)
        for family, values in (sequence_intervals_by_family or {}).items()
    }
    return sorted(
        (_family_plan_activity(key, group, intervals) for key, group in grouped.items()),
        key=lambda value: (
            value.family,
            value.maintenance_types,
            {"change": 0, "review": 1, "other": 2}[value.activity_role],
            value.activity,
            value.component,
        ),
    )


def _family_sequence_rules(ordinary):
    if not ordinary:
        return []
    current = (
        "MP1"
        if "MP1" in ordinary
        else min(ordinary, key=lambda value: maintenance_order(value) or 10_000)
    )
    ordered = []
    visited = set()
    while current in ordinary and current not in visited:
        visited.add(current)
        rule = ordinary[current]
        ordered.append(rule)
        current = rule.next_maintenance
    ordered.extend(
        rule
        for current, rule in sorted(
            ordinary.items(), key=lambda item: maintenance_order(item[0]) or 10_000
        )
        if current not in visited
    )
    return ordered


def _family_plan_specials(plan):
    specials = defaultdict(list)
    for rules in plan.specials.values():
        for rule in rules:
            specials[rule.family].append(
                FamilyPlanSpecialMaintenance(
                    base_maintenance=rule.base_maintenance,
                    special_maintenance=rule.special_maintenance,
                    milestone_km=rule.milestone_km,
                    repetition_km=rule.repetition_km,
                    tolerance_km=rule.tolerance_km,
                )
            )
    return specials


def _family_plan_structure(family, rules, specials, imported, versions):
    substitutions = {rule.special_maintenance for rule in specials}
    ordinary = {code: rule for code, rule in rules.items() if code not in substitutions}
    return FamilyPlanStructure(
        family=family,
        sequence_steps=tuple(
            FamilyPlanSequenceStep(
                current_maintenance=rule.current_maintenance,
                next_maintenance=rule.next_maintenance,
                interval_km=rule.interval_km,
                imported_interval_km=imported[(family, rule.current_maintenance)].interval_km,
                override_version=versions.get((family, rule.current_maintenance)),
            )
            for rule in _family_sequence_rules(ordinary)
        ),
        special_maintenances=tuple(
            sorted(
                specials, key=lambda value: maintenance_order(value.special_maintenance) or 10_000
            )
        ),
    )


def build_family_plan_structures(
    sequence_rows: Iterable[PlanSourceRow],
    special_rows: Iterable[PlanSourceRow],
    sequence_overrides: Iterable[PlanSequenceOverride] = (),
) -> list[FamilyPlanStructure]:
    """Publish ordinary cycles and special MP substitutions from the parsed plan."""
    sequence_values = [row.values for row in sequence_rows]
    special_values = [row.values for row in special_rows]
    overrides = tuple(sequence_overrides)
    imported = build_preventive_plan(sequence_values, special_values)
    plan = build_preventive_plan(sequence_values, special_values, overrides)
    versions = {
        (
            normalize_family(item.family),
            normalize_maintenance_type(item.current_maintenance),
        ): item.version
        for item in overrides
    }
    by_family = defaultdict(dict)
    for (family, current), rule in plan.sequence.items():
        by_family[family][current] = rule
    specials = _family_plan_specials(plan)
    families = sorted(by_family.keys() | {family for family, _ in plan.specials})
    return [
        _family_plan_structure(
            family, by_family[family], specials[family], imported.sequence, versions
        )
        for family in families
    ]


def _classified_master_rows(master_rows, targets):
    effective = []
    seen = set()
    for source in master_rows:
        code = normalized_code(source.values.get("Codigo Producto"))
        rule = targets.get(code)
        values = dict(source.values)
        if rule:
            values["Componente Controlado"] = rule.component
            values["Sistema"] = rule.system
            seen.add(code)
        effective.append(PlanSourceRow(source.row_number, values))
    for row_number, code in enumerate(sorted(targets.keys() - seen), start=1):
        rule = targets[code]
        effective.append(
            PlanSourceRow(
                -row_number,
                {
                    "Codigo Producto": code,
                    "Componente Controlado": rule.component,
                    "Sistema": rule.system,
                    "Activo en Ficha": "SI",
                    "Descripcion ERP": "",
                },
            )
        )
    return effective


def _active_components_by_code(rows):
    components = defaultdict(set)
    for source in rows:
        row = source.values
        if not is_active(row.get("Activo en Ficha")):
            continue
        code = normalized_code(row.get("Codigo Producto"))
        component = normalized_component(row.get("Componente Controlado"))
        if code and component:
            components[code].add(component)
    return components


def _frequency_override_map(frequencies):
    resolved = {}
    for override in frequencies:
        component = normalized_component(override.component)
        family = normalize_family(override.family)
        frequency = override.frequency_km
        if not component or not family or not _valid_override_frequency(frequency):
            raise ComponentOverrideConflict(
                "Toda frecuencia necesita componente, familia y kilómetros mayores que cero."
            )
        key = family, component
        previous = resolved.get(key)
        if previous is not None and previous != frequency:
            raise ComponentOverrideConflict(
                f"El componente {component} tiene dos frecuencias para {family}."
            )
        resolved[key] = float(frequency)
    return resolved


def _valid_override_frequency(value):
    return isfinite(value) and value > 0


def _plan_with_effective_frequency(source, components_by_code, frequencies, require_current):
    values = dict(source.values)
    family = normalize_family(values.get("FAMILIA"))
    code = normalized_code(values.get("CODIGO_PRODUCTO"))
    components = components_by_code.get(code, ())
    matching = {
        frequencies[(family, component)]
        for component in components
        if (family, component) in frequencies
    }
    if len(matching) > 1:
        raise ComponentOverrideConflict(
            f"El código {code} recibe frecuencias incompatibles en {family}."
        )
    if matching:
        values["FRECUENCIA_KM"] = next(iter(matching))
    elif require_current and len(components) == 1:
        # Once the operational value owns the frequency, the plan cannot substitute for it.
        values["FRECUENCIA_KM"] = None
    return PlanSourceRow(source.row_number, values)


def _effective_component_rows(plan_rows, master_rows, targets, frequencies, require_current):
    master = _classified_master_rows(master_rows, targets)
    components = _active_components_by_code(master)
    overrides = _frequency_override_map(frequencies)
    plan = [
        _plan_with_effective_frequency(source, components, overrides, require_current)
        for source in plan_rows
    ]
    return plan, master


def apply_component_overrides(
    plan_rows: list[PlanSourceRow],
    master_rows: list[PlanSourceRow],
    classifications: Iterable[ComponentClassificationOverride] = (),
    frequencies: Iterable[ComponentFrequencyOverride] = (),
    *,
    require_current_frequencies: bool = False,
) -> tuple[list[PlanSourceRow], list[PlanSourceRow]]:
    """Return effective plan/master rows without mutating imported payloads."""
    return _effective_component_rows(
        plan_rows,
        master_rows,
        _classification_targets(classifications),
        frequencies,
        require_current_frequencies,
    )


def _activity_types(value: Any) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            part.strip() for part in normalized_component(value).split("|") if part.strip()
        )
    )


def _catalog_master_index(rows):
    by_code = defaultdict(list)
    for source in rows:
        code = normalized_code(source.values.get("Codigo Producto"))
        if code:
            by_code[code].append(source)
    return by_code


def _catalog_usage(source):
    row = source.values
    mps = tuple(parse_plan_mps(row.get("MP_APLICA")))
    return ComponentPlanUsage(
        source_row=source.row_number,
        family=normalize_identifier(row.get("FAMILIA")),
        activity=normalize_identifier(row.get("ACTIVIDADES")),
        activity_types=_activity_types(row.get("TIPOS_ACTIVIDAD")),
        maintenance_types=mps,
        frequency_km=_number(row.get("FRECUENCIA_KM")),
        description=normalize_identifier(row.get("DESCRIPCION_ERP")),
        quantity_by_mp=tuple((mp, plan_quantity(row, mp)[0]) for mp in mps),
        unit=normalize_identifier(row.get("UNIDAD")),
    )


def _catalog_usages(rows):
    by_code = defaultdict(list)
    for source in rows:
        row = source.values
        if not is_active(row.get("ACTIVO_PLAN")):
            continue
        code = normalized_code(row.get("CODIGO_PRODUCTO"))
        if code and "COTIZAR" not in code:
            by_code[code].append(_catalog_usage(source))
    return by_code


def _active_master_rows(rows):
    return [source for source in rows if is_active(source.values.get("Activo en Ficha"))]


def _preferred_master(active, otherwise):
    candidates = active or otherwise
    return candidates[0].values if candidates else {}


def _master_classification_observations(raw_rows, effective_component, rule):
    pairs = {
        (component, normalized_component(source.values.get("Sistema")))
        for source in raw_rows
        if (component := classified_component(source.values.get("Componente Controlado")))
    }
    observations = []
    if not effective_component:
        _observe(observations, "unclassified", "Código sin componente controlado.")
    if len(pairs) > 1 and rule is None:
        _observe(
            observations,
            "classification_conflict",
            "El maestro contiene clasificaciones diferentes para el mismo código.",
        )
    return observations


def _plan_observations(usages, observations):
    frequency_sets = defaultdict(set)
    for usage in usages:
        if usage.frequency_km is not None:
            frequency_sets[normalize_family(usage.family)].add(usage.frequency_km)
    for family, values in sorted(frequency_sets.items()):
        if len(values) > 1:
            _observe(
                observations,
                "frequency_conflict",
                "El plan contiene frecuencias diferentes para la misma familia.",
                family=family,
            )
    change_frequencies = set()
    for usage in usages:
        if "CAMBIO" not in usage.activity_types:
            continue
        if usage.frequency_km is not None:
            change_frequencies.add(usage.frequency_km)
        else:
            _observe(
                observations,
                "frequency_missing",
                "Hay cambios del plan sin una frecuencia válida.",
                family=usage.family,
                activity=usage.activity,
                source_row=usage.source_row,
            )
    return next(iter(change_frequencies)) if len(change_frequencies) == 1 else None


def _catalog_classification_status(effective_component, rule, issues):
    if not effective_component:
        return "unclassified"
    if rule:
        return "corrected"
    if issues:
        return "conflict" if any("diferentes" in issue for issue in issues) else "pending"
    return "correct"


def _catalog_names(raw, usages):
    name = normalize_identifier(raw.get("Descripcion ERP"))
    return name or (usages[0].description if usages else "")


def _catalog_item(code, raw_rows, effective_rows, usages, rule):
    active_raw = _active_master_rows(raw_rows)
    raw = _preferred_master(active_raw, raw_rows)
    effective = _preferred_master(_active_master_rows(effective_rows), effective_rows)
    component = classified_component(effective.get("Componente Controlado"))
    system = normalized_component(effective.get("Sistema")) if component else ""
    observations = _master_classification_observations(active_raw, component, rule)
    frequency = _plan_observations(usages, observations)
    issues = tuple(dict.fromkeys(observation.message for observation in observations))
    return ComponentCatalogItem(
        code=code,
        erp_name=_catalog_names(raw, usages),
        imported_component=normalized_component(raw.get("Componente Controlado")),
        imported_system=normalized_component(raw.get("Sistema")),
        effective_component=component,
        effective_system=system,
        equivalent_codes=tuple(sorted({rule.code, *rule.equivalent_codes} - {code}))
        if rule
        else (),
        families=tuple(sorted({usage.family for usage in usages if usage.family})),
        activities=tuple(dict.fromkeys(usage.activity for usage in usages if usage.activity)),
        plan_usages=tuple(usages),
        frequency_km=frequency,
        status=_catalog_classification_status(component, rule, issues),
        issues=issues,
        observations=tuple(dict.fromkeys(observations)),
        classification_version=rule.version if rule else None,
    )


def build_component_catalog(
    plan_rows: list[PlanSourceRow],
    master_rows: list[PlanSourceRow],
    classifications: Iterable[ComponentClassificationOverride] = (),
    frequencies: Iterable[ComponentFrequencyOverride] = (),
    *,
    require_current_frequencies: bool = False,
    observed_codes: Iterable[Any] = (),
) -> list[ComponentCatalogItem]:
    """Unify plan, master and observed ERP codes without inferring classifications."""
    targets = _classification_targets(classifications)
    effective_plan, effective_master = _effective_component_rows(
        plan_rows, master_rows, targets, frequencies, require_current_frequencies
    )
    raw = _catalog_master_index(master_rows)
    effective = _catalog_master_index(effective_master)
    usages = _catalog_usages(effective_plan)
    observed = set(filter(None, map(normalized_code, observed_codes)))
    return [
        _catalog_item(
            code,
            raw.get(code, ()),
            effective.get(code, ()),
            usages.get(code, ()),
            targets.get(code),
        )
        for code in sorted(raw.keys() | usages.keys() | targets.keys() | observed)
    ]
