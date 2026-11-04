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
        if alternatives and not any(overlaps(rule["conditions"], b) for b in alternatives):
            raise ValueError("La excepción contradice la compatibilidad de la variante.")
        if any(overlaps(rule["conditions"], old["conditions"]) for old in rules[:index]):
            raise ValueError("Dos excepciones coinciden. Diferencia sus condiciones.")


def resolve_vehicle_frequency(settings, code, variant_id, profile, fallback=None):
    """A technical exception wins; unknown data must not silently use the base value."""
    rules = settings.get("frequency_exceptions", {}).get(str(variant_id), [])
    evaluated = [
        {**rule, "result": branches_result([rule["conditions"]], profile)[0]} for rule in rules
    ]
    matches = [r for r in evaluated if r["result"] == "true"]
    if len(matches) > 1 or any(r["result"] == "conflict" for r in evaluated):
        return {"km": None, "origin": "conflict", "reason": "Revisar excepciones técnicas."}
    if any(r["result"] == "unknown" for r in evaluated):
        return {
            "km": None,
            "origin": "missing_data",
            "reason": "Faltan datos para evaluar una excepción de frecuencia.",
        }
    if matches:
        return {
            "km": matches[0]["frequency_km"],
            "origin": "exception",
            "reason": "Excepción técnica de la variante",
            "exception_id": matches[0]["id"],
        }
    family = profile.get("family", {}).get("value")
    if (
        family
        and str(variant_id) not in settings.get("variant_frequencies", {})
        and code not in settings.get("code_frequencies", {})
    ):
        from allin_core.preventive_status import normalize_family

        values = settings.get("family_frequencies", {}).get(normalize_family(family), {})
        if code in values:
            km = values[code]
            return {
                "km": km,
                "origin": "family_exception",
                "reason": "Excepción por familia y código"
                if km is not None
                else "Frecuencia por revisar",
            }
    km, origin = resolve_frequency(settings, code, variant_id, fallback)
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
