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


def infer_plan_component_frequencies(
    plan_rows: list[PlanSourceRow],
    master_rows: list[PlanSourceRow],
    classifications: Iterable[ComponentClassificationOverride] = (),
) -> tuple[ComponentFrequencyOverride, ...]:
    """Infer safe initial current frequencies from the imported plan.

    A component/family pair is returned only when every active change row has
    one positive value and all those values agree. Missing or contradictory
    source values remain pending for a user decision.
    """

    effective_plan, effective_master = apply_component_overrides(
        plan_rows,
        master_rows,
        classifications,
    )
    components_by_code: dict[str, set[str]] = defaultdict(set)
    for source in effective_master:
        if not is_active(source.values.get("Activo en Ficha")):
            continue
        code = normalized_code(source.values.get("Codigo Producto"))
        component = normalized_component(source.values.get("Componente Controlado"))
        if code and component:
            components_by_code[code].add(component)

    observed: dict[tuple[str, str], list[float | None]] = defaultdict(list)
    for source in effective_plan:
        values = source.values
        if not is_active(values.get("ACTIVO_PLAN")):
            continue
        if "CAMBIO" not in _activity_types(values.get("TIPOS_ACTIVIDAD")):
            continue
        family = normalize_family(values.get("FAMILIA"))
        code = normalized_code(values.get("CODIGO_PRODUCTO"))
        components = components_by_code.get(code, set())
        if not family or len(components) != 1:
            continue
        component = next(iter(components))
        observed[(family, component)].append(_number(values.get("FRECUENCIA_KM")))

    inferred: list[ComponentFrequencyOverride] = []
    for (family, component), values in sorted(observed.items()):
        positives = {float(value) for value in values if value is not None and value > 0}
        if len(positives) != 1 or len(positives) != len({value for value in values}):
            continue
        inferred.append(
            ComponentFrequencyOverride(
                component=component,
                family=family,
                frequency_km=next(iter(positives)),
            )
        )
    return tuple(inferred)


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


def infer_independent_policy_from_master(
    component: str,
    codes: Iterable[str],
    frequencies_by_code: Mapping[str, Iterable[float | None]],
) -> IndependentComponentPolicy | None:
    """Build a conservative initial policy from active Maestro rows.

    Every current code must have exactly one positive frequency. A component
    with missing or contradictory values is left for human review. When codes
    differ, the most common value becomes the base (the shortest value breaks
    a tie) and explicit code exceptions preserve every other Maestro value.
    """

    normalized_name = normalized_component(component)
    normalized_codes = tuple(
        sorted({normalized_code(value) for value in codes if normalized_code(value)})
    )
    if not normalized_name or not normalized_codes:
        return None

    raw_by_code: dict[str, list[float | None]] = defaultdict(list)
    for raw_code, raw_values in frequencies_by_code.items():
        code = normalized_code(raw_code)
        if code:
            raw_by_code[code].extend(raw_values)

    resolved: dict[str, float] = {}
    for code in normalized_codes:
        raw_values = raw_by_code.get(code, [])
        values: set[float] = set()
        invalid = not raw_values
        for raw_value in raw_values:
            if raw_value is None or not isfinite(raw_value) or raw_value <= 0:
                invalid = True
                continue
            values.add(round(float(raw_value), 6))
        if invalid or len(values) != 1:
            return None
        resolved[code] = next(iter(values))

    counts = Counter(resolved.values())
    default_frequency = min(
        value for value, count in counts.items() if count == max(counts.values())
    )
    vary_by_code = len(counts) > 1
    rules = tuple(
        IndependentFrequencyRule(code=code, frequency_km=frequency)
        for code, frequency in sorted(resolved.items())
        if vary_by_code and frequency != default_frequency
    )
    return IndependentComponentPolicy(
        component=normalized_name,
        default_frequency_km=default_frequency,
        vary_by_code=vary_by_code,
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
    if not isfinite(raw.frequency_km) or raw.frequency_km <= 0:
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
    if not isfinite(policy.default_frequency_km) or policy.default_frequency_km <= 0:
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
    return number if isfinite(number) and number > 0 else None


def _classification_targets(
    overrides: Iterable[ComponentClassificationOverride],
) -> dict[str, ComponentClassificationOverride]:
    targets: dict[str, ComponentClassificationOverride] = {}
    for override in overrides:
        code = normalized_code(override.code)
        component = normalized_component(override.component)
        system = normalized_component(override.system)
        if not code or (system and not component):
            raise ComponentOverrideConflict(
                "La corrección necesita un componente cuando hay sistema, o ambos vacíos "
                "para dejar el código sin clasificar."
            )
        normalized = replace(
            override,
            code=code,
            component=component,
            system=system,
            equivalent_codes=tuple(
                sorted(
                    {
                        normalized_code(item)
                        for item in override.equivalent_codes
                        if normalized_code(item) and normalized_code(item) != code
                    }
                )
            ),
        )
        for target in (normalized.code, *normalized.equivalent_codes):
            previous = targets.get(target)
            if previous and (previous.component, previous.system) != (
                normalized.component,
                normalized.system,
            ):
                raise ComponentOverrideConflict(
                    f"El código {target} pertenece a dos correcciones incompatibles."
                )
            targets[target] = normalized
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


def build_family_plan_component_activities(
    items: Iterable[ComponentCatalogItem],
    sequence_intervals_by_family: dict[str, tuple[float, ...]] | None = None,
) -> list[FamilyPlanComponentActivity]:
    """Group effective component rows for the family-plan workspace.

    Change takes precedence when a source row is both change and inspection. Pure
    inspections remain reviews, while the remaining activity types are kept as
    other work so the web view does not silently omit them.
    """

    catalog_items = list(items)
    codes_by_component: dict[str, set[str]] = defaultdict(set)
    for item in catalog_items:
        component = normalized_component(item.effective_component)
        if component:
            codes_by_component[component].add(item.code)
            codes_by_component[component].update(item.equivalent_codes)

    grouped: dict[tuple[str, str, str, str, str], dict[str, set[Any]]] = {}
    for item in catalog_items:
        component = normalized_component(item.effective_component)
        system = normalized_component(item.effective_system)
        if not component:
            continue
        for usage in item.plan_usages:
            family = normalize_family(usage.family)
            activity = normalize_identifier(usage.activity)
            if not family or not activity:
                continue
            if "CAMBIO" in usage.activity_types:
                activity_role = "change"
            elif "INSPECCION" in usage.activity_types:
                activity_role = "review"
            else:
                activity_role = "other"
            values = grouped.setdefault(
                (family, activity, component, system, activity_role),
                {
                    "activity_types": set(),
                    "maintenance_types": set(),
                    "codes": set(),
                    "frequencies": set(),
                    "source_rows": set(),
                    "parts": [],
                },
            )
            values["activity_types"].update(usage.activity_types)
            values["maintenance_types"].update(usage.maintenance_types)
            values["codes"].add(item.code)
            values["source_rows"].add(usage.source_row)
            values["parts"].append(
                {
                    "code": item.code,
                    "associated_codes": tuple(sorted(codes_by_component[component] - {item.code})),
                    "description": usage.description,
                    "component": component,
                    "quantity_by_mp": dict(usage.quantity_by_mp),
                    "unit": usage.unit,
                    "source_row": usage.source_row,
                }
            )
            if usage.frequency_km is not None:
                values["frequencies"].add(usage.frequency_km)

    intervals_by_family = {
        normalize_family(family): tuple(float(value) for value in values if value > 0)
        for family, values in (sequence_intervals_by_family or {}).items()
    }
    result = []
    for (family, activity, component, system, activity_role), values in grouped.items():
        frequencies = values["frequencies"]
        frequency = next(iter(frequencies)) if len(frequencies) == 1 else None
        sequence_intervals = intervals_by_family.get(family, ())
        if frequency is None or not sequence_intervals:
            frequency_role = "unresolved"
        elif any(
            isclose(frequency, interval, rel_tol=0, abs_tol=0.01) for interval in sequence_intervals
        ):
            frequency_role = "sequence_interval"
        else:
            frequency_role = "component_interval"
        result.append(
            FamilyPlanComponentActivity(
                family=family,
                activity=activity,
                component=component,
                system=system,
                activity_role=activity_role,
                activity_types=tuple(sorted(values["activity_types"])),
                maintenance_types=tuple(
                    sorted(
                        values["maintenance_types"],
                        key=lambda value: int(value.removeprefix("MP")),
                    )
                ),
                codes=tuple(sorted(values["codes"])),
                frequency_km=frequency,
                frequency_role=frequency_role,
                conflicting=len(frequencies) > 1,
                source_rows=tuple(sorted(values["source_rows"])),
                parts=tuple(
                    sorted(values["parts"], key=lambda part: (part["code"], part["source_row"]))
                ),
            )
        )
    return sorted(
        result,
        key=lambda value: (
            value.family,
            value.maintenance_types,
            {"change": 0, "review": 1, "other": 2}[value.activity_role],
            value.activity,
            value.component,
        ),
    )


def build_family_plan_structures(
    sequence_rows: Iterable[PlanSourceRow],
    special_rows: Iterable[PlanSourceRow],
    sequence_overrides: Iterable[PlanSequenceOverride] = (),
) -> list[FamilyPlanStructure]:
    """Build ordered ordinary cycles and their special MP substitutions.

    ``build_preventive_plan`` remains the parsing authority.  This function only
    turns the same rules into a stable read model for the family-plan screen.
    """

    sequence_values = [row.values for row in sequence_rows]
    special_values = [row.values for row in special_rows]
    overrides = tuple(sequence_overrides)
    imported_plan = build_preventive_plan(sequence_values, special_values)
    plan = build_preventive_plan(sequence_values, special_values, overrides)
    override_versions = {
        (
            normalize_family(item.family),
            normalize_maintenance_type(item.current_maintenance),
        ): item.version
        for item in overrides
    }
    families = sorted(
        {family for family, _ in plan.sequence} | {family for family, _ in plan.specials}
    )
    result: list[FamilyPlanStructure] = []
    for family in families:
        specials = tuple(
            FamilyPlanSpecialMaintenance(
                base_maintenance=rule.base_maintenance,
                special_maintenance=rule.special_maintenance,
                milestone_km=rule.milestone_km,
                repetition_km=rule.repetition_km,
                tolerance_km=rule.tolerance_km,
            )
            for (_, _), rules in plan.specials.items()
            for rule in rules
            if rule.family == family
        )
        special_names = {rule.special_maintenance for rule in specials}
        ordinary = {
            current: rule
            for (rule_family, current), rule in plan.sequence.items()
            if rule_family == family and current not in special_names
        }
        ordered_rules = []
        if ordinary:
            start = (
                "MP1"
                if "MP1" in ordinary
                else min(
                    ordinary,
                    key=lambda value: maintenance_order(value) or 10_000,
                )
            )
            current = start
            visited: set[str] = set()
            while current in ordinary and current not in visited:
                visited.add(current)
                rule = ordinary[current]
                ordered_rules.append(rule)
                current = rule.next_maintenance
            ordered_rules.extend(
                rule
                for current, rule in sorted(
                    ordinary.items(),
                    key=lambda item: maintenance_order(item[0]) or 10_000,
                )
                if current not in visited
            )
        result.append(
            FamilyPlanStructure(
                family=family,
                sequence_steps=tuple(
                    FamilyPlanSequenceStep(
                        current_maintenance=rule.current_maintenance,
                        next_maintenance=rule.next_maintenance,
                        interval_km=rule.interval_km,
                        imported_interval_km=imported_plan.sequence[
                            (rule.family, rule.current_maintenance)
                        ].interval_km,
                        override_version=override_versions.get(
                            (rule.family, rule.current_maintenance)
                        ),
                    )
                    for rule in ordered_rules
                ),
                special_maintenances=tuple(
                    sorted(
                        specials,
                        key=lambda value: maintenance_order(value.special_maintenance) or 10_000,
                    )
                ),
            )
        )
    return result


def apply_component_overrides(
    plan_rows: list[PlanSourceRow],
    master_rows: list[PlanSourceRow],
    classifications: Iterable[ComponentClassificationOverride] = (),
    frequencies: Iterable[ComponentFrequencyOverride] = (),
    *,
    require_current_frequencies: bool = False,
) -> tuple[list[PlanSourceRow], list[PlanSourceRow]]:
    """Return effective plan/master rows without mutating imported payloads."""

    targets = _classification_targets(classifications)
    effective_master: list[PlanSourceRow] = []
    seen_codes: set[str] = set()
    for source in master_rows:
        code = normalized_code(source.values.get("Codigo Producto"))
        rule = targets.get(code)
        values = dict(source.values)
        if rule:
            values["Componente Controlado"] = rule.component
            values["Sistema"] = rule.system
            seen_codes.add(code)
        effective_master.append(PlanSourceRow(source.row_number, values))

    synthetic_row = -1
    for code, rule in sorted(targets.items()):
        if code in seen_codes or any(
            normalized_code(row.values.get("Codigo Producto")) == code for row in master_rows
        ):
            continue
        effective_master.append(
            PlanSourceRow(
                synthetic_row,
                {
                    "Codigo Producto": code,
                    "Componente Controlado": rule.component,
                    "Sistema": rule.system,
                    "Activo en Ficha": "SI",
                    "Descripcion ERP": "",
                },
            )
        )
        synthetic_row -= 1

    component_by_code: dict[str, set[str]] = defaultdict(set)
    for source in effective_master:
        if not is_active(source.values.get("Activo en Ficha")):
            continue
        code = normalized_code(source.values.get("Codigo Producto"))
        component = normalized_component(source.values.get("Componente Controlado"))
        if code and component:
            component_by_code[code].add(component)

    frequency_map: dict[tuple[str, str], float] = {}
    for override in frequencies:
        component = normalized_component(override.component)
        family = normalize_family(override.family)
        if (
            not component
            or not family
            or not isfinite(override.frequency_km)
            or override.frequency_km <= 0
        ):
            raise ComponentOverrideConflict(
                "Toda frecuencia necesita componente, familia y kilómetros mayores que cero."
            )
        key = (family, component)
        previous = frequency_map.get(key)
        if previous is not None and previous != override.frequency_km:
            raise ComponentOverrideConflict(
                f"El componente {component} tiene dos frecuencias para {family}."
            )
        frequency_map[key] = float(override.frequency_km)

    effective_plan: list[PlanSourceRow] = []
    for source in plan_rows:
        values = dict(source.values)
        family = normalize_family(values.get("FAMILIA"))
        code = normalized_code(values.get("CODIGO_PRODUCTO"))
        components = component_by_code.get(code, set())
        matching = {
            frequency_map[(family, component)]
            for component in components
            if (family, component) in frequency_map
        }
        if len(matching) > 1:
            raise ComponentOverrideConflict(
                f"El código {code} recibe frecuencias incompatibles en {family}."
            )
        if matching:
            values["FRECUENCIA_KM"] = next(iter(matching))
        elif require_current_frequencies and len(components) == 1:
            # Once migration initializes the operational value, calculations
            # must not silently fall back to a second value from Excel.
            values["FRECUENCIA_KM"] = None
        effective_plan.append(PlanSourceRow(source.row_number, values))
    return effective_plan, effective_master


def _activity_types(value: Any) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            part.strip() for part in normalized_component(value).split("|") if part.strip()
        )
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

    classifications = tuple(classifications)
    frequencies = tuple(frequencies)
    targets = _classification_targets(classifications)
    effective_plan, effective_master = apply_component_overrides(
        plan_rows,
        master_rows,
        classifications,
        frequencies,
        require_current_frequencies=require_current_frequencies,
    )

    raw_master: dict[str, list[PlanSourceRow]] = defaultdict(list)
    effective_master_by_code: dict[str, list[PlanSourceRow]] = defaultdict(list)
    for source in master_rows:
        code = normalized_code(source.values.get("Codigo Producto"))
        if code:
            raw_master[code].append(source)
    for source in effective_master:
        code = normalized_code(source.values.get("Codigo Producto"))
        if code:
            effective_master_by_code[code].append(source)

    usages: dict[str, list[ComponentPlanUsage]] = defaultdict(list)
    plan_names: dict[str, str] = {}
    for source in effective_plan:
        row = source.values
        if not is_active(row.get("ACTIVO_PLAN")):
            continue
        code = normalized_code(row.get("CODIGO_PRODUCTO"))
        if not code or "COTIZAR" in code:
            continue
        plan_names.setdefault(code, normalize_identifier(row.get("DESCRIPCION_ERP")))
        usages[code].append(
            ComponentPlanUsage(
                source_row=source.row_number,
                family=normalize_identifier(row.get("FAMILIA")),
                activity=normalize_identifier(row.get("ACTIVIDADES")),
                activity_types=_activity_types(row.get("TIPOS_ACTIVIDAD")),
                maintenance_types=tuple(parse_plan_mps(row.get("MP_APLICA"))),
                frequency_km=_number(row.get("FRECUENCIA_KM")),
                description=normalize_identifier(row.get("DESCRIPCION_ERP")),
                quantity_by_mp=tuple(
                    (mp, plan_quantity(row, mp)[0]) for mp in parse_plan_mps(row.get("MP_APLICA"))
                ),
                unit=normalize_identifier(row.get("UNIDAD")),
            )
        )

    items = []
    observed = {normalized_code(code) for code in observed_codes if normalized_code(code)}
    for code in sorted(set(raw_master) | set(usages) | set(targets) | observed):
        raw_rows = raw_master.get(code, [])
        effective_rows = effective_master_by_code.get(code, [])
        active_raw = [row for row in raw_rows if is_active(row.values.get("Activo en Ficha"))]
        preferred_raw = (active_raw or raw_rows or [PlanSourceRow(0, {})])[0].values
        active_effective = [
            row for row in effective_rows if is_active(row.values.get("Activo en Ficha"))
        ]
        preferred_effective = (active_effective or effective_rows or [PlanSourceRow(0, {})])[
            0
        ].values
        imported_pairs = {
            (
                classified_component(row.values.get("Componente Controlado")),
                normalized_component(row.values.get("Sistema")),
            )
            for row in active_raw
            if classified_component(row.values.get("Componente Controlado"))
        }
        code_usages = usages.get(code, [])
        effective_component = classified_component(preferred_effective.get("Componente Controlado"))
        effective_system = (
            normalized_component(preferred_effective.get("Sistema")) if effective_component else ""
        )
        rule = targets.get(code)
        observations = []

        if not effective_component:
            _observe(observations, "unclassified", "Código sin componente controlado.")
        if len(imported_pairs) > 1 and rule is None:
            _observe(
                observations,
                "classification_conflict",
                "El maestro contiene clasificaciones diferentes para el mismo código.",
            )
        frequency_sets: dict[str, set[float]] = defaultdict(set)
        for usage in code_usages:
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
        change_usages = [usage for usage in code_usages if "CAMBIO" in usage.activity_types]
        for usage in change_usages:
            if usage.frequency_km is None:
                _observe(
                    observations,
                    "frequency_missing",
                    "Hay cambios del plan sin una frecuencia válida.",
                    family=usage.family,
                    activity=usage.activity,
                    source_row=usage.source_row,
                )

        issues = list(dict.fromkeys(observation.message for observation in observations))

        unique_frequencies = {
            usage.frequency_km for usage in change_usages if usage.frequency_km is not None
        }
        frequency_km = next(iter(unique_frequencies)) if len(unique_frequencies) == 1 else None
        if rule and not effective_component:
            status = "unclassified"
        elif rule:
            status = "corrected"
        elif not effective_component:
            status = "unclassified"
        elif issues:
            status = "conflict" if any("diferentes" in issue for issue in issues) else "pending"
        else:
            status = "correct"
        items.append(
            ComponentCatalogItem(
                code=code,
                erp_name=normalize_identifier(preferred_raw.get("Descripcion ERP"))
                or plan_names.get(code, ""),
                imported_component=normalized_component(preferred_raw.get("Componente Controlado")),
                imported_system=normalized_component(preferred_raw.get("Sistema")),
                effective_component=effective_component,
                effective_system=effective_system,
                equivalent_codes=(
                    tuple(sorted(({rule.code, *rule.equivalent_codes}) - {code})) if rule else ()
                ),
                families=tuple(sorted({usage.family for usage in code_usages if usage.family})),
                activities=tuple(
                    dict.fromkeys(usage.activity for usage in code_usages if usage.activity)
                ),
                plan_usages=tuple(code_usages),
                frequency_km=frequency_km,
                status=status,
                issues=tuple(dict.fromkeys(issues)),
                observations=tuple(dict.fromkeys(observations)),
                classification_version=rule.version if rule else None,
            )
        )
    return items
