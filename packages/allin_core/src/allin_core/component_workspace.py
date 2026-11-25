"""Current frequency inheritance and human-reviewed classification suggestions."""

from math import isfinite

from allin_core.compatibility import branches_result
from allin_core.variant_keywords import keyword_suggestions


def resolve_frequency(settings, code="", variant_id=None, fallback=None):
    """An explicit child wins, then its parent; legacy values are only a fallback."""
    for value, origin in (
        (settings.get("code_frequencies", {}).get(code), "code"),
        (settings.get("variant_frequencies", {}).get(str(variant_id)), "variant"),
        (settings.get("default_frequency_km"), "component"),
        (fallback, "existing"),
    ):
        if value is not None and isfinite(float(value)) and float(value) > 0:
            return float(value), origin
    return None, "undefined"


def validate_frequency_exceptions(rules, alternatives=()):
    """Flat, mutually exclusive AND rules; no implicit ordering or technical aliases."""

    def overlaps(left, right):
        right = {c["attribute"]: set(c["values"]) for c in right}
        return not any(
            c["attribute"] in right and not set(c["values"]) & right[c["attribute"]] for c in left
        )

    for index, rule in enumerate(rules):
        if any(condition["attribute"] == "family" for condition in rule["conditions"]):
            raise ValueError("Las excepciones de frecuencia por familia están retiradas.")
        if alternatives and not any(overlaps(rule["conditions"], b) for b in alternatives):
            raise ValueError("La excepción contradice la compatibilidad de la variante.")
        if any(overlaps(rule["conditions"], old["conditions"]) for old in rules[:index]):
            raise ValueError("Dos excepciones coinciden. Diferencia sus condiciones.")


def frequency_exception_levels(settings, variant_id, origin):
    exceptions = settings.get("frequency_exceptions", {})
    if variant_id and (rules := exceptions.get(str(variant_id))):
        yield "de la variante", rules
    if origin not in {"code", "variant"} and (rules := exceptions.get("component")):
        yield "del componente", rules


def resolve_vehicle_frequency(settings, code, variant_id, profile, fallback=None):
    """Resolve variant rules, then general rules where the frequency is inherited."""
    km, origin = resolve_frequency(settings, code, variant_id, fallback)
    for scope, rules in frequency_exception_levels(settings, variant_id, origin):
        evaluated = [(rule, branches_result([rule["conditions"]], profile)[0]) for rule in rules]
        matches = [rule for rule, result in evaluated if result == "true"]
        if len(matches) > 1 or any(result == "conflict" for _, result in evaluated):
            return {"km": None, "origin": "conflict", "reason": "Revisar excepciones técnicas."}
        if any(result == "unknown" for _, result in evaluated):
            return {
                "km": None,
                "origin": "missing_data",
                "reason": "Faltan datos para evaluar una excepción de frecuencia.",
            }
        if matches:
            return {
                "km": matches[0]["frequency_km"],
                "origin": "exception",
                "reason": f"Excepción técnica {scope}",
                "exception_id": matches[0]["id"],
            }
    return {"km": km, "origin": origin, "reason": ""}


def uniform_frequency(values):
    values = list(values)
    if not values or any(
        value is None or not isfinite(float(value)) or float(value) <= 0 for value in values
    ):
        return None
    distinct = {float(value) for value in values if float(value) > 0}
    return next(iter(distinct)) if len(distinct) == 1 else None


def unified_suggestions(candidates, configurations, dismissed=()):
    """One card per exact code; specific variant matches take precedence over base."""
    matched = keyword_suggestions(candidates, configurations)
    result = {item["code"]: {**item, "destinations": []} for item in candidates}
    for target, items in matched.items():
        for item in items:
            result[item["code"]]["description"] = item["description"]
            result[item["code"]]["destinations"].append(target)
    dismissed = set(dismissed)
    for item in result.values():
        specific = [target for target in item["destinations"] if target != "component"]
        item["destinations"] = specific or item["destinations"]
        item["dismissed"] = item["code"] in dismissed
        item.pop("descriptions", None)
    return list(result.values())
