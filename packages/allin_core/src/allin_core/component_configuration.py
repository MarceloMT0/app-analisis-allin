"""Current catalog review, independent of immutable imported plan evidence."""

from collections import Counter, defaultdict
from dataclasses import asdict

from allin_core.compatibility import ATTRIBUTES, evaluate
from allin_core.component_management import (
    ComponentCatalogObservation,
    resolve_independent_component_frequency,
)
from allin_core.component_workspace import (
    frequency_exception_levels,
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
    "independent": "Control independiente",
    "undefined": "Sin frecuencia definida",
}


def _frequency_range_state(minimum, maximum, missing):
    if minimum is None:
        return "undefined"
    if missing:
        return "missing"
    return "uniform" if minimum == maximum else "variable"


def frequency_summary(values, default=None):
    values = list(values) or ([default] if default else [])
    positive = [km for value in values if value is not None and (km := float(value)) > 0]
    minimum = min(positive, default=None)
    maximum = max(positive, default=None)
    return {
        "frequency_km": uniform_frequency(values),
        "frequency_min_km": minimum,
        "frequency_max_km": maximum,
        "frequency_state": _frequency_range_state(minimum, maximum, len(positive) < len(values)),
    }


def _planned_change_frequencies(item):
    changes = defaultdict(list)
    for usage in item.plan_usages:
        if "CAMBIO" in usage.activity_types:
            changes[normalize_family(usage.family)].append(usage.frequency_km)
    return changes


def _stale_association(item, policy):
    return bool(
        policy
        and (policy["component"], policy["system"])
        != (item.effective_component, item.effective_system)
    )


def _uses_compatibility(policy):
    return bool(policy and policy.get("active") and policy.get("alternatives"))


def _profile_attributes(policy, exclusions, frequency_rules):
    used = {"family"}
    for branch in (*policy.get("alternatives", ()), *exclusions):
        used.update(condition["attribute"] for condition in branch)
    for rule in frequency_rules:
        used.update(condition["attribute"] for condition in rule["conditions"])
    return tuple(sorted(used))


def _profile_key(fields, attributes):
    values = (fields.get(attribute, {}) for attribute in attributes)
    return tuple(
        (field.get("state"), field.get("value_id"), field.get("value")) for field in values
    )


class _CatalogRules:
    def __init__(self, item, settings, policy, independent):
        self.item = item
        self.settings = settings
        self.policy = policy
        self.stale = _stale_association(item, policy)
        self.association = {} if self.stale else policy or {}
        self.active_rule = _uses_compatibility(policy)
        self.variant = self.association.get("variant_id")
        self.exclusions = self.association.get("exclusions", [])
        self.base, self.origin = resolve_frequency(
            settings, item.code, self.variant, item.frequency_km
        )
        self.frequency_rules = [
            rule
            for _, rules in frequency_exception_levels(settings, self.variant, self.origin)
            for rule in rules
        ]
        self.changes = _planned_change_frequencies(item)
        self.required = self._requires_frequency(independent)
        self.independent = independent if not self.changes else None
        if self.origin in {"existing", "undefined"} and self.independent:
            self.base, _ = resolve_independent_component_frequency(
                self.independent, code=item.code, family=""
            )
            self.origin = "independent"
        self.attributes = _profile_attributes(policy or {}, self.exclusions, self.frequency_rules)
        self.family_fallbacks = {}

    def _requires_frequency(self, independent):
        # Only a current choice can require frequency. Imported gaps in the MP plan cannot.
        return bool(
            independent
            or resolve_frequency(self.settings, self.item.code, self.variant)[0] is not None
            or self.frequency_rules
        )

    def includes(self, family):
        # A technical rule declares its own scope. Otherwise the plan limits scope by family.
        if self.active_rule or self.stale or self.frequency_rules:
            return True
        return family in self.changes if self.changes else bool(self.independent)

    def _fallback(self, family):
        if family in self.changes:
            if family not in self.family_fallbacks:
                self.family_fallbacks[family] = uniform_frequency(self.changes[family])
            return self.family_fallbacks[family]
        if self.independent:
            frequency, _ = resolve_independent_component_frequency(
                self.independent, code=self.item.code, family=family
            )
            return frequency
        return self.item.frequency_km

    def _frequency_applies(self, compatibility):
        return compatibility in {"compatible", "undefined"} and bool(
            self.changes or self.required or self.settings
        )

    def evaluate(self, fields, family):
        compatibility = evaluate(
            fields,
            self.policy,
            self.exclusions,
            "Revisar asociación del código." if self.stale else "",
        )["state"]
        if not self._frequency_applies(compatibility):
            return compatibility, None
        fallback = self._fallback(family)
        if self.independent and fallback is None:
            return "not_applicable", None
        frequency = resolve_vehicle_frequency(
            self.settings, self.item.code, self.variant, fields, fallback
        )
        if self.independent and frequency["origin"] == "existing":
            frequency["origin"] = "independent"
        return compatibility, frequency

    def fallback_frequencies(self):
        # Older batches may lack fleet profiles. Count plan fallback without inventing vehicles.
        for family, values in self.changes.items():
            yield resolve_vehicle_frequency(
                self.settings,
                self.item.code,
                self.variant,
                {"family": {"state": "known", "value": family}},
                uniform_frequency(values),
            )


def _new_family_group():
    return {"states": Counter(), "frequencies": [], "origins": set()}


class _ConfigurationReview:
    def __init__(self, rules):
        self.rules = rules
        self.groups = defaultdict(_new_family_group)
        self.frequencies = []
        self.frequency_origins = set()
        self.missing_frequency = False
        self.missing_technical = False
        self.compatibility_padrons = set()
        self.frequency_padrons = set()
        self.frequency_conflict = False
        self.conflict = rules.stale

    def _add_frequency(self, frequency):
        km, origin = frequency["km"], frequency["origin"]
        self.frequencies.append(km)
        self.missing_frequency |= self.rules.required and km is None
        self.missing_technical |= origin == "missing_data"
        self.frequency_conflict |= origin == "conflict"
        self.conflict |= origin == "conflict"

    def _record_profile(self, family, compatibility, frequency):
        group = self.groups[family]
        self.conflict |= compatibility == "conflict"
        if frequency is None:
            return group["states"], compatibility, False
        # Repeated profiles change vehicle counts, never the resolved frequency range.
        self._add_frequency(frequency)
        origin = frequency["origin"]
        label = ORIGINS.get(origin, frequency["reason"])
        group["frequencies"].append(frequency["km"])
        group["origins"].add(label)
        self.frequency_origins.add(label)
        return group["states"], compatibility, origin == "missing_data"

    def _count_vehicle(self, padron, profile):
        states, compatibility, missing_frequency = profile
        states[compatibility] += 1
        if compatibility == "missing_data":
            self.compatibility_padrons.add(str(padron))
        if missing_frequency:
            self.frequency_padrons.add(str(padron))

    def add_fleet(self, fleet):
        evaluated, families = {}, {}
        for padron, vehicle in fleet.items():
            fields = vehicle["fields"]
            family_value = fields.get("family", {}).get("value") or "Sin familia"
            if family_value not in families:
                family = normalize_family(family_value)
                families[family_value] = family if self.rules.includes(family) else None
            family = families[family_value]
            if family is None:
                continue
            key = _profile_key(fields, self.rules.attributes)
            if key not in evaluated:
                compatibility, frequency = self.rules.evaluate(fields, family)
                evaluated[key] = self._record_profile(family, compatibility, frequency)
            self._count_vehicle(padron, evaluated[key])
        if not fleet:
            for frequency in self.rules.fallback_frequencies():
                self._add_frequency(frequency)

    def observation_list(self):
        if self.rules.stale:
            yield ComponentCatalogObservation(
                "association_conflict",
                "La asociación de compatibilidad pertenece a otro componente o sistema.",
            )
        if self.compatibility_padrons:
            yield ComponentCatalogObservation(
                "compatibility_missing_data",
                "Faltan datos técnicos para evaluar la compatibilidad de algunos padrones.",
                padrons=tuple(sorted(self.compatibility_padrons)),
            )
        if self.missing_frequency:
            yield self._missing_frequency_observation()
        if self.conflict and not self.rules.stale:
            yield ComponentCatalogObservation(
                "frequency_current_conflict"
                if self.frequency_conflict
                else "configuration_conflict",
                "Hay un conflicto en la configuración técnica actual.",
            )

    def _missing_frequency_observation(self):
        message = (
            "Faltan datos técnicos para evaluar una excepción de frecuencia."
            if self.missing_technical
            else "Hay configuraciones actuales sin una frecuencia válida."
        )
        return ComponentCatalogObservation(
            "frequency_technical_missing"
            if self.missing_technical
            else "frequency_current_missing",
            message,
            padrons=tuple(sorted(self.frequency_padrons)),
        )

    def frequency_source(self):
        if len(self.frequency_origins) == 1:
            return next(iter(self.frequency_origins))
        if self.frequency_origins:
            return "Según configuración del vehículo"
        return ORIGINS.get(self.rules.origin, self.rules.origin)

    def family_summaries(self):
        return [
            {
                "family": family,
                "vehicles": sum(group["states"].values()),
                "compatibility": dict(group["states"]),
                **frequency_summary(group["frequencies"]),
                "frequency_source": ", ".join(sorted(group["origins"])),
            }
            for family, group in sorted(self.groups.items())
        ]


def _classification_state(item, conflict, issues):
    if not item.effective_component:
        return "unclassified"
    if conflict or any("diferentes" in issue for issue in issues):
        return "conflict"
    if issues:
        return "pending"
    return "corrected" if item.classification_version is not None else "correct"


def _describe_branches(branches, labels):
    return [
        " · ".join(
            f"{ATTRIBUTES.get(condition['attribute'], ('Padrón',))[0]}: "
            + " o ".join(labels.get(value, value) for value in condition["values"])
            for condition in branch
        )
        for branch in branches
    ]


def _configuration_details(rules, review, summary, labels):
    defined = rules.active_rule and not rules.stale
    policy = rules.policy or {}
    return {
        **summary,
        "frequency_source": review.frequency_source(),
        "variant_name": rules.association.get("variant_name"),
        "compatibility_defined": defined,
        "alternatives": _describe_branches(policy["alternatives"], labels) if defined else [],
        "exclusions": _describe_branches(rules.exclusions, labels),
        "policy_version": policy.get("version"),
        "variant_version": policy.get("variant_version"),
        "families": review.family_summaries(),
    }


def current_component_configuration(item, settings, policy, fleet, labels, independent=None):
    """Resolve current use, then frequency for potentially applicable vehicles."""
    rules = _CatalogRules(item, settings, policy, independent)
    review = _ConfigurationReview(rules)
    review.add_fleet(fleet)
    issues = [issue for issue in item.issues if issue not in LEGACY_FREQUENCY_ISSUES]
    observations = [
        observation
        for observation in getattr(item, "observations", ())
        if observation.message not in LEGACY_FREQUENCY_ISSUES
    ]
    for observation in review.observation_list():
        issues.append(observation.message)
        observations.append(observation)
    summary = frequency_summary(review.frequencies, rules.base)
    return {
        **summary,
        "status": _classification_state(item, review.conflict, issues),
        "issues": issues,
        "observations": [asdict(observation) for observation in observations],
        "configuration": _configuration_details(rules, review, summary, labels),
    }
