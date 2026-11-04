"""Current catalog review, independent of immutable imported plan evidence."""

from collections import Counter, defaultdict

from allin_core.compatibility import ATTRIBUTES, evaluate
from allin_core.component_management import resolve_independent_component_frequency
from allin_core.component_workspace import (
    resolve_frequency,
    resolve_vehicle_frequency,
    uniform_frequency,
)
from allin_core.preventive_status import normalize_family

LEGACY_FREQUENCY_ISSUES = {
    "Hay cambios del plan sin una frecuencia válida.",
    "El plan contiene frecuencias diferentes para la misma familia.",
}
ORIGINS = {
    "component": "General del componente",
    "variant": "Variante",
    "code": "Código",
    "existing": "Plan vigente",
    "exception": "Excepción técnica",
    "family_exception": "Excepción por familia y código",
    "independent": "Control independiente",
    "undefined": "Sin frecuencia definida",
}


def frequency_summary(values, default=None):
    values = list(values)
    if not values:
        values = [default] if default else []
    positive = [float(v) for v in values if v is not None and float(v) > 0]
    return {
        "frequency_km": uniform_frequency(values),
        "frequency_min_km": min(positive) if positive else None,
        "frequency_max_km": max(positive) if positive else None,
        "frequency_state": (
            "missing"
            if len(positive) < len(values)
            else "uniform"
            if positive and min(positive) == max(positive)
            else "variable"
            if positive
            else "undefined"
        ),
    }


def current_component_configuration(item, settings, policy, fleet, labels, independent=None):
    """Resolve current use first, then frequency only for potentially applicable buses.

    The plan remains evidence/fallback. It never overrides an explicit current rule.
    No declaration does not imply compatibility, and an explicit unresolved exception
    never becomes a valid general frequency. Equal profiles are evaluated once.
    """
    code = item.code
    stale = bool(
        policy
        and (policy["component"], policy["system"])
        != (item.effective_component, item.effective_system)
    )
    variant = policy.get("variant_id") if policy and not stale else None
    changes = defaultdict(list)
    for usage in item.plan_usages:
        if "CAMBIO" in usage.activity_types:
            changes[normalize_family(usage.family)].append(usage.frequency_km)
    # A classified inventory code is not automatically a maintenance control.
    # Workspace settings can exist solely from adapting the imported catalog.
    required = bool(changes or independent)
    base, origin = resolve_frequency(settings, code, variant, item.frequency_km)
    if origin in {"existing", "undefined"} and independent and not changes:
        base, origin = resolve_independent_component_frequency(independent, code=code, family="")
        origin = "independent"
    issues = [v for v in item.issues if v not in LEGACY_FREQUENCY_ISSUES]
    if stale:
        issues.append("La asociación de compatibilidad pertenece a otro componente o sistema.")
    active_rule = bool(policy and policy.get("active") and policy.get("alternatives"))
    exclusions = policy.get("exclusions", []) if policy and not stale else []
    groups = defaultdict(lambda: {"states": Counter(), "frequencies": [], "origins": set()})
    all_frequencies = []
    frequency_origins = set()
    missing_compatibility = False
    conflict = stale
    missing_frequency = False
    missing_technical = False
    evaluated = {}
    used = {"family"}
    for branch in (*(policy.get("alternatives", []) if policy else []), *exclusions):
        used.update(c["attribute"] for c in branch)
    for rule in settings.get("frequency_exceptions", {}).get(str(variant), []):
        used.update(c["attribute"] for c in rule["conditions"])
    for vehicle in fleet.values():
        fields = vehicle["fields"]
        family = normalize_family(fields.get("family", {}).get("value") or "Sin familia")
        if not active_rule and not stale and family not in changes and not independent:
            continue
        # Family scope is a fallback only; a declared technical rule has its own scope.
        if not active_rule and not stale and changes and family not in changes:
            continue
        key = tuple(
            (
                a,
                fields.get(a, {}).get("state"),
                fields.get(a, {}).get("value_id"),
                fields.get(a, {}).get("value"),
            )
            for a in sorted(used)
        )
        if key not in evaluated:
            compatibility = evaluate(
                fields, policy, exclusions, "Revisar asociación del código." if stale else ""
            )["state"]
            resolved = None
            if (required or settings) and compatibility in {"compatible", "undefined"}:
                fallback = uniform_frequency(changes.get(family, []))
                fallback = fallback if family in changes else item.frequency_km
                if independent and not changes:
                    fallback, _ = resolve_independent_component_frequency(
                        independent, code=code, family=family
                    )
                    if fallback is None:
                        compatibility = "not_applicable"
                if compatibility in {"compatible", "undefined"}:
                    resolved = resolve_vehicle_frequency(settings, code, variant, fields, fallback)
                    if independent and not changes and resolved["origin"] == "existing":
                        resolved["origin"] = "independent"
                    legacy_values = {v for v in changes.get(family, []) if v is not None}
                    if resolved["origin"] == "undefined" and len(legacy_values) > 1:
                        resolved["origin"] = "conflict"
                        resolved["reason"] = "Frecuencias de respaldo contradictorias."
            evaluated[key] = compatibility, resolved
        compatibility, resolved = evaluated[key]
        group = groups[family]
        group["states"][compatibility] += 1
        missing_compatibility |= compatibility == "missing_data"
        conflict |= compatibility == "conflict"
        if resolved is not None:
            km = resolved["km"]
            group["frequencies"].append(km)
            all_frequencies.append(km)
            group["origins"].add(ORIGINS.get(resolved["origin"], resolved["reason"]))
            frequency_origins.add(ORIGINS.get(resolved["origin"], resolved["reason"]))
            missing_frequency |= required and km is None
            missing_technical |= resolved["origin"] == "missing_data"
            conflict |= resolved["origin"] == "conflict"
    # Synthetic/older batches may not yet contain a fleet. Preserve unresolved
    # plan fallback values, without inventing vehicles or compatibility results.
    if not fleet and required:
        for family, values in changes.items():
            resolved = resolve_vehicle_frequency(
                settings,
                code,
                variant,
                {
                    "family": {"state": "known", "value": family},
                },
                uniform_frequency(values),
            )
            all_frequencies.append(resolved["km"])
            missing_frequency |= resolved["km"] is None
            missing_technical |= resolved["origin"] == "missing_data"
            conflict |= resolved["origin"] == "conflict"
    if missing_compatibility:
        issues.append("Faltan datos técnicos para evaluar la compatibilidad de algunos padrones.")
    if missing_frequency:
        issues.append(
            "Faltan datos técnicos para evaluar una excepción de frecuencia."
            if missing_technical
            else "Hay configuraciones actuales sin una frecuencia válida."
        )
    if conflict and not stale:
        issues.append("Hay un conflicto en la configuración técnica actual.")
    if not item.effective_component:
        status = "unclassified"
    elif conflict or any("diferentes" in v for v in issues):
        status = "conflict"
    elif issues:
        status = "pending"
    else:
        status = "corrected" if item.classification_version is not None else "correct"

    def describe(branches):
        return [
            " · ".join(
                f"{ATTRIBUTES.get(c['attribute'], ('Padrón',))[0]}: "
                + " o ".join(labels.get(v, v) for v in c["values"])
                for c in branch
            )
            for branch in branches
        ]

    summary = frequency_summary(all_frequencies, base)
    configuration = {
        **summary,
        "frequency_source": (
            next(iter(frequency_origins))
            if len(frequency_origins) == 1
            else "Según configuración del vehículo"
            if frequency_origins
            else ORIGINS.get(origin, origin)
        ),
        "variant_name": policy.get("variant_name") if policy and not stale else None,
        "compatibility_defined": active_rule and not stale,
        "alternatives": describe(policy["alternatives"]) if active_rule and not stale else [],
        "exclusions": describe(exclusions),
        "policy_version": policy.get("version") if policy else None,
        "variant_version": policy.get("variant_version") if policy else None,
        "families": [
            {
                "family": family,
                "vehicles": sum(g["states"].values()),
                "compatibility": dict(g["states"]),
                **frequency_summary(g["frequencies"]),
                "frequency_source": ", ".join(sorted(g["origins"])),
            }
            for family, g in sorted(groups.items())
        ],
    }
    return {**summary, "status": status, "issues": issues, "configuration": configuration}
